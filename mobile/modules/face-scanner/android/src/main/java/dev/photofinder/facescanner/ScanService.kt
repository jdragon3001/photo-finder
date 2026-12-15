package dev.photofinder.facescanner

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder

/** Keeps a scan going after the person leaves the app, with its progress and a Stop button in a notification. */
class ScanService : Service() {
  companion object {
    private const val CHANNEL = "scan"
    private const val NOTE = 7301
    private const val STOP = "dev.photofinder.facescanner.STOP"
    /** Called when the person taps Stop or Android ends the service. */
    @Volatile var onStop: (() -> Unit)? = null
    @Volatile private var running = false
    // Whether the app still wants the service. A stop that lands while the service is still starting
    // must wait for it: stopping before startForeground() crashes the app.
    @Volatile private var wanted = false
    @Volatile private var title = ""

    /** False when Android won't start it, such as when the app is no longer on screen. */
    fun start(ctx: Context, title: String, text: String, done: Int, total: Int): Boolean {
      this.title = title
      wanted = true
      val nm = ctx.getSystemService(NotificationManager::class.java)
      nm.createNotificationChannel(NotificationChannel(CHANNEL, "Scanning photos", NotificationManager.IMPORTANCE_LOW).apply {
        setShowBadge(false)
      })
      val intent = Intent(ctx, ScanService::class.java)
        .putExtra("title", title).putExtra("text", text).putExtra("done", done).putExtra("total", total)
      return try {
        ctx.startForegroundService(intent)
        true
      } catch (e: IllegalStateException) {
        android.util.Log.w("PhotoFinder", "Background scan refused", e)
        false
      }
    }

    fun update(ctx: Context, text: String, done: Int, total: Int) {
      if (running) ctx.getSystemService(NotificationManager::class.java).notify(NOTE, note(ctx, title, text, done, total))
    }

    fun stop(ctx: Context) {
      wanted = false
      if (running) ctx.stopService(Intent(ctx, ScanService::class.java))
    }

    private fun note(ctx: Context, title: String, text: String, done: Int, total: Int): Notification {
      val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
      val open = ctx.packageManager.getLaunchIntentForPackage(ctx.packageName)?.let { PendingIntent.getActivity(ctx, 0, it, flags) }
      val stop = PendingIntent.getService(ctx, 1, Intent(ctx, ScanService::class.java).setAction(STOP), flags)
      return Notification.Builder(ctx, CHANNEL)
        .setSmallIcon(R.drawable.pf_scan)
        .setContentTitle(title)
        .setContentText(text)
        .setProgress(maxOf(total, 1), done, total == 0)
        .setOngoing(true)
        .setOnlyAlertOnce(true)
        .setCategory(Notification.CATEGORY_PROGRESS)
        .setContentIntent(open)
        .addAction(Notification.Action.Builder(null, "Stop", stop).build())
        .apply { if (Build.VERSION.SDK_INT >= 31) setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE) }
        .build()
    }
  }

  override fun onBind(intent: Intent?): IBinder? = null

  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    if (intent?.action == STOP) {
      finish()
      return START_NOT_STICKY
    }
    val n = note(this, intent?.getStringExtra("title") ?: "", intent?.getStringExtra("text") ?: "",
      intent?.getIntExtra("done", 0) ?: 0, intent?.getIntExtra("total", 0) ?: 0)
    startForeground(NOTE, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
    running = true
    if (!wanted) {
      running = false
      stopSelf()
    }
    return START_NOT_STICKY
  }

  // Android 15 and later allow this kind of service six hours a day; the scan carries on when the app is opened.
  override fun onTimeout(startId: Int, fgsType: Int) = finish()

  override fun onDestroy() {
    running = false
    super.onDestroy()
  }

  private fun finish() {
    running = false
    stopSelf()
    onStop?.invoke()
  }
}
