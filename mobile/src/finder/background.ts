// Keeps a big scan going after the person leaves the app: the Lock Screen progress card on iPhone
// (iOS 26 and later), a progress notification with a Stop button on Android.
import { AppState, PermissionsAndroid, Platform } from 'react-native';
import FaceScanner from '../../modules/face-scanner';

/** Smaller scans finish before anyone leaves; no need for a card or a notification. */
export const BACKGROUND_FROM = 20;
const TITLE = 'Finding your photos';
const line = (done: number, total: number) => `${done.toLocaleString()} of ${total.toLocaleString()} photos`;

let on = false;

/** Asks the phone to keep scanning in the background. Only works while the app is on screen. */
export async function keepScanning(total: number, onStop: () => void): Promise<boolean> {
  if (AppState.currentState !== 'active') return false;
  stop.current = onStop;
  on = await FaceScanner.beginBackground(total, TITLE, line(0, total)).catch((e: unknown) => {
    console.warn('Background scan unavailable', e);
    return false;
  });
  if (on && Platform.OS === 'android' && Platform.Version >= 33) {
    // Without it the scan still runs; only the progress notification is hidden.
    PermissionsAndroid.request('android.permission.POST_NOTIFICATIONS').catch((e: unknown) => {
    // Best effort: the scan itself goes on without it.
    console.warn('Notification permission', e);
  });
  }
  return on;
}

export function reportProgress(done: number, total: number) {
  if (on) FaceScanner.updateBackground(done, total, line(done, total)).catch((e: unknown) => {
    // Best effort: the scan itself goes on without it.
    console.warn('Background progress', e);
  });
}

export function letGo(finished: boolean) {
  if (!on) return;
  on = false;
  FaceScanner.endBackground(finished).catch((e: unknown) => {
    // Best effort: the scan itself goes on without it.
    console.warn('Background end', e);
  });
}

export const inBackgroundMode = () => on;

const stop: { current: (() => void) | null } = { current: null };
// The person cancelled it, or the phone ended it: pause like leaving the app used to.
FaceScanner.addListener('onBackgroundStop', () => {
  on = false;
  stop.current?.();
});
