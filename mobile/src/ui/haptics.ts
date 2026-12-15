import * as Haptics from 'expo-haptics';

// A buzz is a nicety: on a phone without a haptic motor, or with it switched off, stay still.
const quiet = (p: Promise<void>) => p.catch(() => undefined);

export const tick = () => quiet(Haptics.selectionAsync());
export const tap = (strong: boolean) =>
  quiet(Haptics.impactAsync(strong ? Haptics.ImpactFeedbackStyle.Medium : Haptics.ImpactFeedbackStyle.Light));
export const done = (ok = true) =>
  quiet(Haptics.notificationAsync(ok ? Haptics.NotificationFeedbackType.Success : Haptics.NotificationFeedbackType.Warning));
