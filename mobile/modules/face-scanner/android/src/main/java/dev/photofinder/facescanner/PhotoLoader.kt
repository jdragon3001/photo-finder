package dev.photofinder.facescanner

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ImageDecoder
import android.graphics.Paint
import android.net.Uri
import java.io.File
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** Reads a photo upright, shrunk so its long side is at most maxSide, as ARGB pixels. */
class PhotoLoader(private val context: Context) {
  private fun source(uri: String): ImageDecoder.Source =
    if (uri.startsWith("content://")) ImageDecoder.createSource(context.contentResolver, Uri.parse(uri))
    else ImageDecoder.createSource(File(Uri.parse(uri).path ?: uri))

  /** Decodes at reduced size; returns the pixels and the photo's full upright size. */
  fun load(uri: String, maxSide: Int): Pair<Pixels, Pair<Int, Int>> {
    var full = 0 to 0
    val bmp = ImageDecoder.decodeBitmap(source(uri)) { decoder, info, _ ->
      val w = info.size.width; val h = info.size.height
      full = w to h
      val scale = min(1.0, maxSide.toDouble() / max(w, h))
      if (scale < 1) decoder.setTargetSize(max(1, (w * scale).roundToInt()), max(1, (h * scale).roundToInt()))
      decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
      decoder.memorySizePolicy = ImageDecoder.MEMORY_POLICY_DEFAULT
    }
    val px = toPixels(bmp)
    return px to full
  }

  companion object {
    fun toPixels(src: Bitmap): Pixels {
      val bmp = if (src.config == Bitmap.Config.ARGB_8888) src else src.copy(Bitmap.Config.ARGB_8888, false)
      val out = IntArray(bmp.width * bmp.height)
      bmp.getPixels(out, 0, bmp.width, 0, 0, bmp.width, bmp.height)
      val p = Pixels(bmp.width, bmp.height, out)
      if (bmp !== src) bmp.recycle()
      src.recycle()
      return p
    }

    /** A smaller copy, for the second look at a tight snip of a face. */
    fun resized(p: Pixels, scale: Double): Pixels {
      val src = Bitmap.createBitmap(p.argb, p.width, p.height, Bitmap.Config.ARGB_8888)
      val w = max(1, (p.width * scale).roundToInt()); val h = max(1, (p.height * scale).roundToInt())
      val dst = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
      Canvas(dst).drawBitmap(src, null, android.graphics.Rect(0, 0, w, h), Paint(Paint.FILTER_BITMAP_FLAG))
      src.recycle()
      return toPixels(dst)
    }
  }
}
