package dev.photofinder.facescanner

import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import android.content.ClipData
import android.content.Intent
import android.net.Uri
import java.nio.ByteBuffer
import java.nio.ByteOrder

class FaceScannerModule : Module() {
  private var scanner: Scanner? = null

  @Synchronized
  private fun loaded(): Scanner = scanner ?: Scanner(
    appContext.reactContext ?: throw CodedException("NoContext", "The app is not ready", null)
  ).also { scanner = it }

  override fun definition() = ModuleDefinition {
    Name("FaceScanner")
    Events("onBackgroundStop")

    OnCreate {
      ScanService.onStop = { sendEvent("onBackgroundStop", mapOf<String, Any>()) }
    }

    // Asks the phone to keep scanning after the person leaves the app. False when it won't.
    AsyncFunction("beginBackground") { total: Int, title: String, subtitle: String ->
      val ctx = appContext.reactContext ?: return@AsyncFunction false
      ScanService.start(ctx, title, subtitle, 0, total)
    }

    AsyncFunction("updateBackground") { done: Int, total: Int, subtitle: String ->
      appContext.reactContext?.let { ScanService.update(it, subtitle, done, total) }
    }

    AsyncFunction("endBackground") { _: Boolean ->
      appContext.reactContext?.let { ScanService.stop(it) }
    }

    AsyncFunction("load") {
      mapOf("accelerator" to loaded().accelerator)
    }

    // Finds every face in a photo and returns one face fingerprint per face.
    // uri: content:// for the photo library, or file:// for a picked file.
    AsyncFunction("analyze") { uri: String, reference: Boolean ->
      // A huge photo can run out of memory; fail that one photo instead of the app.
      val r = try { loaded().analyse(uri, reference) } catch (e: OutOfMemoryError) { throw Exception("Photo too large to read", e) }
      val boxes = ArrayList<Double>()
      for (f in r.faces) {
        boxes.add(f.box[0].toDouble() / r.width); boxes.add(f.box[1].toDouble() / r.height)
        boxes.add(f.box[2].toDouble() / r.width); boxes.add(f.box[3].toDouble() / r.height)
      }
      val bytes = ByteBuffer.allocate(r.embeddings.size * 512 * 4).order(ByteOrder.LITTLE_ENDIAN)
      for (e in r.embeddings) for (x in e) bytes.putFloat(x)
      mapOf("boxes" to boxes, "scores" to r.faces.map { it.score.toDouble() }, "embeddings" to bytes.array(), "width" to r.width, "height" to r.height)
    }

    // The system share sheet, for photos already on the phone (content:// URIs).
    AsyncFunction("share") { uris: List<String> ->
      val activity = appContext.currentActivity ?: return@AsyncFunction false
      val list = ArrayList(uris.map { Uri.parse(it) })
      val send = if (list.size == 1) Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, list[0])
        else Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, list)
      send.type = "image/*"
      send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
      send.clipData = ClipData.newRawUri(null, list[0]).apply { list.drop(1).forEach { addItem(ClipData.Item(it)) } }
      activity.startActivity(Intent.createChooser(send, null))
      true
    }
  }
}
