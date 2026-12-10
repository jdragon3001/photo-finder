package dev.photofinder.facescanner

import kotlin.math.ceil
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

// The model maths, kept identical to the Swift copy and to tools/reference.py.

class Pixels(val width: Int, val height: Int, val argb: IntArray)

class Face(val score: Float, var box: FloatArray, var marks: FloatArray)

object FaceMath {
  const val CONF = 0.6f
  const val NMS_IOU = 0.4f
  // Where the eyes, nose and mouth corners sit in a standard 112x112 face crop.
  private val TEMPLATE = doubleArrayOf(38.2946, 51.6963, 73.5318, 51.5014, 56.0252, 71.7366, 41.5493, 92.3655, 70.7299, 92.2041)

  private val priorCache = HashMap<Long, FloatArray>()

  @Synchronized
  fun priors(h: Int, w: Int): FloatArray {
    if (priorCache.size > 16) priorCache.clear()  // photo shapes vary; keep only recent ones
    return priorCache.getOrPut(h.toLong() * 100_000 + w) { makePriors(h, w) }
  }

  private fun makePriors(h: Int, w: Int): FloatArray {
    val out = ArrayList<Float>()
    for ((step, sizes) in listOf(8 to intArrayOf(16, 32), 16 to intArrayOf(64, 128), 32 to intArrayOf(256, 512))) {
      val fh = (h + step - 1) / step
      val fw = (w + step - 1) / step
      for (i in 0 until fh) for (j in 0 until fw) for (s in sizes) {
        out.add((j + 0.5f) * step / w)
        out.add((i + 0.5f) * step / h)
        out.add(s.toFloat() / w)
        out.add(s.toFloat() / h)
      }
    }
    return out.toFloatArray()
  }

  /** BGR minus the training means, channels first, padded with black to W x H. */
  fun detectorInput(img: Pixels, W: Int, H: Int): FloatArray {
    val n = W * H
    val input = FloatArray(3 * n)
    java.util.Arrays.fill(input, 0, n, -104f)
    java.util.Arrays.fill(input, n, 2 * n, -117f)
    java.util.Arrays.fill(input, 2 * n, 3 * n, -123f)
    for (y in 0 until img.height) {
      for (x in 0 until img.width) {
        val c = img.argb[y * img.width + x]
        val d = y * W + x
        input[d] = (c and 0xff) - 104f
        input[n + d] = ((c shr 8) and 0xff) - 117f
        input[2 * n + d] = ((c shr 16) and 0xff) - 123f
      }
    }
    return input
  }

  fun decode(loc: FloatArray, conf: FloatArray, lm: FloatArray, W: Int, H: Int): List<Face> {
    val p = priors(H, W)
    val found = ArrayList<Face>()
    for (a in 0 until conf.size / 2) {
      val score = conf[a * 2 + 1]
      if (score < CONF) continue
      val px = p[a * 4]; val py = p[a * 4 + 1]; val pw = p[a * 4 + 2]; val ph = p[a * 4 + 3]
      val cx = px + loc[a * 4] * 0.1f * pw
      val cy = py + loc[a * 4 + 1] * 0.1f * ph
      val bw = pw * exp(loc[a * 4 + 2] * 0.2f)
      val bh = ph * exp(loc[a * 4 + 3] * 0.2f)
      val box = floatArrayOf((cx - bw / 2) * W, (cy - bh / 2) * H, (cx + bw / 2) * W, (cy + bh / 2) * H)
      val marks = FloatArray(10)
      for (m in 0 until 5) {
        marks[m * 2] = (px + lm[a * 10 + m * 2] * 0.1f * pw) * W
        marks[m * 2 + 1] = (py + lm[a * 10 + m * 2 + 1] * 0.1f * ph) * H
      }
      found.add(Face(score, box, marks))
    }
    found.sortByDescending { it.score }
    val kept = ArrayList<Face>()
    for (f in found) if (kept.all { iou(it.box, f.box) <= NMS_IOU }) kept.add(f)
    return kept
  }

  private fun iou(a: FloatArray, b: FloatArray): Float {
    val w = max(0f, min(a[2], b[2]) - max(a[0], b[0]))
    val h = max(0f, min(a[3], b[3]) - max(a[1], b[1]))
    val inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)
  }

  /** The 112x112 face crop as model input: RGB scaled to [-1, 1], channels first.
   *  Each crop pixel averages k*k bilinear samples, so big faces shrink smoothly. */
  fun alignedCrop(src: Pixels, marks: FloatArray, k0: Double): FloatArray {
    var sx = 0.0; var sy = 0.0; var dx = 0.0; var dy = 0.0
    for (i in 0 until 5) {
      sx += marks[i * 2] * k0 / 5; sy += marks[i * 2 + 1] * k0 / 5
      dx += TEMPLATE[i * 2] / 5; dy += TEMPLATE[i * 2 + 1] / 5
    }
    var num1 = 0.0; var num2 = 0.0; var den = 0.0
    for (i in 0 until 5) {
      val ax = marks[i * 2] * k0 - sx; val ay = marks[i * 2 + 1] * k0 - sy
      val bx = TEMPLATE[i * 2] - dx; val by = TEMPLATE[i * 2 + 1] - dy
      num1 += ax * bx + ay * by
      num2 += ax * by - ay * bx
      den += ax * ax + ay * ay
    }
    val a = num1 / den; val b = num2 / den
    val tx = dx - (a * sx - b * sy); val ty = dy - (b * sx + a * sy)
    val s2 = a * a + b * b
    val ia = a / s2; val ib = -b / s2
    val k = min(8, max(1, ceil(1 / sqrt(s2)).toInt()))
    val w = src.width; val h = src.height; val px = src.argb
    val out = FloatArray(3 * 112 * 112)
    val inv = 1.0 / (k * k)
    for (oy in 0 until 112) {
      for (ox in 0 until 112) {
        var r = 0.0; var g = 0.0; var bl = 0.0
        for (jy in 0 until k) {
          for (jx in 0 until k) {
            val u = ox + (jx + 0.5) / k - tx
            val v = oy + (jy + 0.5) / k - ty
            val X = ia * u - ib * v - 0.5
            val Y = ib * u + ia * v - 0.5
            val x0 = floor(X).toInt(); val y0 = floor(Y).toInt()
            val fx = X - x0; val fy = Y - y0
            for (q in 0 until 4) {
              val xx = x0 + (q and 1); val yy = y0 + (q shr 1)
              if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue
              val wt = (if (q and 1 == 1) fx else 1 - fx) * (if (q shr 1 == 1) fy else 1 - fy)
              val c = px[yy * w + xx]
              r += ((c shr 16) and 0xff) * wt; g += ((c shr 8) and 0xff) * wt; bl += (c and 0xff) * wt
            }
          }
        }
        val d = oy * 112 + ox
        out[d] = ((r * inv - 127.5) / 127.5).toFloat()
        out[12544 + d] = ((g * inv - 127.5) / 127.5).toFloat()
        out[25088 + d] = ((bl * inv - 127.5) / 127.5).toFloat()
      }
    }
    return out
  }

  fun normalized(v: FloatArray): FloatArray {
    var s = 0f
    for (x in v) s += x * x
    val n = sqrt(s)
    return FloatArray(v.size) { v[it] / n }
  }
}
