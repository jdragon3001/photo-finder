import Foundation
import ImageIO
import Photos
import UIKit

enum PhotoLoaderError: Error, CustomStringConvertible {
  case notFound(String), unreadable(String)
  var description: String {
    switch self {
    case .notFound(let u): return "Photo not found: \(u)"
    case .unreadable(let u): return "Photo could not be read: \(u)"
    }
  }
}

/// Reads a photo upright, shrunk so its long side is at most `maxSide`, as RGBA pixels.
enum PhotoLoader {
  static func originalSize(_ uri: String) -> (Int, Int)? {
    if uri.hasPrefix("ph://") {
      guard let asset = asset(uri) else { return nil }
      return (asset.pixelWidth, asset.pixelHeight)
    }
    guard let url = fileURL(uri), let src = CGImageSourceCreateWithURL(url as CFURL, nil),
          let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
          let w = props[kCGImagePropertyPixelWidth] as? Int, let h = props[kCGImagePropertyPixelHeight] as? Int
    else { return nil }
    let o = props[kCGImagePropertyOrientation] as? Int ?? 1
    return o >= 5 ? (h, w) : (w, h)
  }

  static func load(_ uri: String, maxSide: Int) throws -> Pixels {
    if uri.hasPrefix("ph://") { return try loadAsset(uri, maxSide: maxSide) }
    guard let url = fileURL(uri), let src = CGImageSourceCreateWithURL(url as CFURL, nil) else {
      throw PhotoLoaderError.unreadable(uri)
    }
    let opts: [CFString: Any] = [
      kCGImageSourceThumbnailMaxPixelSize: maxSide,
      kCGImageSourceCreateThumbnailFromImageAlways: true,
      kCGImageSourceCreateThumbnailWithTransform: true,
      kCGImageSourceShouldCacheImmediately: true,
    ]
    guard let cg = CGImageSourceCreateThumbnailAtIndex(src, 0, opts as CFDictionary) else {
      throw PhotoLoaderError.unreadable(uri)
    }
    return try render(width: cg.width, height: cg.height, uri: uri) { ctx, rect in
      ctx.draw(cg, in: rect)
    }
  }

  private static func fileURL(_ uri: String) -> URL? {
    if uri.hasPrefix("file://") { return URL(string: uri) }
    return URL(fileURLWithPath: uri)
  }

  private static func asset(_ uri: String) -> PHAsset? {
    let id = String(uri.dropFirst("ph://".count))
    return PHAsset.fetchAssets(withLocalIdentifiers: [id], options: nil).firstObject
  }

  private static func loadAsset(_ uri: String, maxSide: Int) throws -> Pixels {
    guard let asset = asset(uri) else { throw PhotoLoaderError.notFound(uri) }
    let long = max(asset.pixelWidth, asset.pixelHeight)
    let scale = min(1, Double(maxSide) / Double(max(1, long)))
    let target = CGSize(width: (Double(asset.pixelWidth) * scale).rounded(), height: (Double(asset.pixelHeight) * scale).rounded())
    let opts = PHImageRequestOptions()
    opts.isSynchronous = true
    opts.deliveryMode = .highQualityFormat
    opts.resizeMode = .exact
    opts.isNetworkAccessAllowed = true  // photos kept in iCloud: fetch a copy of the size asked for
    opts.version = .current
    var image: UIImage?
    PHImageManager.default().requestImage(for: asset, targetSize: target, contentMode: .aspectFit, options: opts) { img, _ in
      image = img
    }
    guard let img = image, let cg = img.cgImage else { throw PhotoLoaderError.unreadable(uri) }
    // The image can come back in a different orientation; draw it upright at the size it really is.
    let upright = img.imageOrientation == .left || img.imageOrientation == .right
      || img.imageOrientation == .leftMirrored || img.imageOrientation == .rightMirrored
    let w = upright ? cg.height : cg.width, h = upright ? cg.width : cg.height
    return try render(width: w, height: h, uri: uri) { ctx, rect in
      UIGraphicsPushContext(ctx)
      ctx.translateBy(x: 0, y: rect.height)
      ctx.scaleBy(x: 1, y: -1)
      UIImage(cgImage: cg, scale: 1, orientation: img.imageOrientation).draw(in: rect)
      UIGraphicsPopContext()
    }
  }

  /// Draws into an sRGB RGBA buffer whose first row is the top of the photo.
  static func render(width: Int, height: Int, uri: String, draw: (CGContext, CGRect) -> Void) throws -> Pixels {
    var buf = [UInt8](repeating: 0, count: width * height * 4)
    let ok = buf.withUnsafeMutableBytes { raw -> Bool in
      guard let ctx = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                bytesPerRow: width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return false }
      ctx.interpolationQuality = .high
      ctx.setFillColor(gray: 0, alpha: 1)
      ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
      draw(ctx, CGRect(x: 0, y: 0, width: width, height: height))
      return true
    }
    if !ok { throw PhotoLoaderError.unreadable(uri) }
    return Pixels(width: width, height: height, rgba: buf)
  }

  /// A smaller copy, for the second look at a tight snip of a face.
  static func resized(_ p: Pixels, scale: Double) throws -> Pixels {
    let w = max(1, Int((Double(p.width) * scale).rounded())), h = max(1, Int((Double(p.height) * scale).rounded()))
    var copy = p.rgba
    let cg: CGImage? = copy.withUnsafeMutableBytes { raw in
      CGContext(data: raw.baseAddress, width: p.width, height: p.height, bitsPerComponent: 8, bytesPerRow: p.width * 4,
                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)?.makeImage()
    }
    guard let image = cg else { throw PhotoLoaderError.unreadable("resize") }
    return try render(width: w, height: h, uri: "resize") { ctx, rect in ctx.draw(image, in: rect) }
  }
}
