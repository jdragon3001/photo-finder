package dev.photofinder.facescanner

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.File
import java.nio.FloatBuffer
import kotlin.math.max
import kotlin.math.roundToInt

/** Runs the two face models. Detector: RetinaFace-R34 (MIT). Recognizer: TFace IR-50 (Apache-2.0). */
class Scanner(context: Context) {
  companion object {
    const val DET_SIDE = 1024
    const val CROP_FULL_BELOW = 112f  // a face narrower than this on the 1024 copy is cut from a sharper copy
    const val FULL_SIDE = 4096
    const val DET = "retinaface_r34.fp16.onnx"
    const val REC = "tface_ir50.fp16.onnx"
  }

  private val env = OrtEnvironment.getEnvironment()
  private val loader = PhotoLoader(context)
  private val detector: OrtSession
  private val recognizer: OrtSession
  val accelerator = "cpu"
  // One photo on the models at a time; decoding the next photo overlaps with it.
  private val modelLock = Any()

  init {
    val dir = File(context.noBackupFilesDir, "models").apply { mkdirs() }
    fun model(name: String): String {
      // Assets are packed in the app; ONNX Runtime wants a file it can map, so copy once.
      val out = File(dir, name)
      if (!out.exists()) {
        val tmp = File(dir, "$name.tmp")
        context.assets.open(name).use { i -> tmp.outputStream().use { o -> i.copyTo(o, 1 shl 20) } }
        tmp.renameTo(out)
      }
      return out.path
    }
    val opts = OrtSession.SessionOptions().apply {
      // ALL_OPT converts MaxPool to an NHWC form that the Android CPU build has no kernel for.
      setOptimizationLevel(OrtSession.SessionOptions.OptLevel.EXTENDED_OPT)
      setIntraOpNumThreads(max(1, minOf(4, Runtime.getRuntime().availableProcessors())))
      // Every photo has its own padded size. The memory pool and per-size memory plans would keep
      // growing with each new size (gigabytes over a camera roll), so both are off.
      setCPUArenaAllocator(false)
      setMemoryPatternOptimization(false)
    }
    detector = env.createSession(model(DET), opts)
    recognizer = env.createSession(model(REC), opts)
  }

  class Result(val width: Int, val height: Int, val faces: List<Face>, val embeddings: List<FloatArray>)

  fun analyse(uri: String, reference: Boolean): Result {
    val (img, fullSize) = loader.load(uri, DET_SIDE)
    var faces = synchronized(modelLock) { detect(img) }
    if (faces.isEmpty() && reference) {
      // A tight snip of a face: give the detector some margin around it.
      val pad = (max(img.width, img.height) / 2.0).roundToInt()
      val pw = img.width + 2 * pad; val ph = img.height + 2 * pad
      val padded = IntArray(pw * ph) { 0xff808080.toInt() }
      for (y in 0 until img.height) System.arraycopy(img.argb, y * img.width, padded, (y + pad) * pw + pad, img.width)
      val big = Pixels(pw, ph, padded)
      val scale = minOf(1.0, DET_SIDE.toDouble() / max(pw, ph))
      val small = PhotoLoader.resized(big, scale)
      faces = synchronized(modelLock) { detect(small) }.onEach { f ->
        f.box = FloatArray(4) { f.box[it] / scale.toFloat() }
        f.marks = FloatArray(10) { f.marks[it] / scale.toFloat() }
      }
      val emb = embed(big, faces, 1.0)
      faces.forEach { f -> f.box = FloatArray(4) { f.box[it] - pad } }
      return Result(img.width, img.height, faces, emb)
    }
    var source = img
    var k = 1.0
    val smallest = faces.minOfOrNull { it.box[2] - it.box[0] }
    if (smallest != null && smallest < CROP_FULL_BELOW && max(fullSize.first, fullSize.second) > max(img.width, img.height)) {
      // Only as sharp as the smallest face needs: big enough for it to fill a 112px crop.
      val side = minOf(FULL_SIDE, kotlin.math.ceil(DET_SIDE * CROP_FULL_BELOW / maxOf(smallest, 1f).toDouble()).toInt())
      val (full, _) = loader.load(uri, side)
      if (full.width > img.width) {
        source = full
        k = full.width.toDouble() / img.width
      }
    }
    val e = embed(source, faces, k)
    return Result(img.width, img.height, faces, e)
  }

  private fun detect(img: Pixels): List<Face> {
    // Pad to a multiple of 32, as the web app does; most photos share one shape.
    val W = (img.width + 31) / 32 * 32
    val H = (img.height + 31) / 32 * 32
    val input = FaceMath.detectorInput(img, W, H)
    OnnxTensor.createTensor(env, FloatBuffer.wrap(input), longArrayOf(1, 3, H.toLong(), W.toLong())).use { t ->
      detector.run(mapOf("input" to t)).use { out ->
        fun flat(name: String): FloatArray {
          val v = out.get(name).get() as OnnxTensor
          val b = v.floatBuffer
          return FloatArray(b.remaining()).also { b.get(it) }
        }
        return FaceMath.decode(flat("loc"), flat("conf"), flat("landmarks"), W, H)
      }
    }
  }

  private fun embed(src: Pixels, faces: List<Face>, k: Double): List<FloatArray> {
    if (faces.isEmpty()) return emptyList()
    val per = 3 * 112 * 112
    val input = FloatArray(faces.size * per)
    faces.forEachIndexed { i, f -> System.arraycopy(FaceMath.alignedCrop(src, f.marks, k), 0, input, i * per, per) }
    synchronized(modelLock) {
      OnnxTensor.createTensor(env, FloatBuffer.wrap(input), longArrayOf(faces.size.toLong(), 3, 112, 112)).use { t ->
        recognizer.run(mapOf("input" to t)).use { out ->
          val b = (out.get("emb").get() as OnnxTensor).floatBuffer
          return faces.indices.map { i ->
            val e = FloatArray(512)
            b.position(i * 512)
            b.get(e)
            FaceMath.normalized(e)
          }
        }
      }
    }
  }
}
