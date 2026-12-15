import { useEffect } from 'react';
import { StyleSheet, Text } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFinder } from '../../finder/store';
import { radius, useTheme } from '../theme';

/** A short message near the bottom that rises in and fades away. */
export function Toast() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useFinder(s => s.toast);
  const show = useSharedValue(0);
  useEffect(() => {
    if (!toast) return;
    show.set(0);
    show.set(withSpring(1, { damping: 18, stiffness: 220 }));
    const fade = setTimeout(() => show.set(withTiming(0, { duration: 220 })), 2600);
    return () => clearTimeout(fade);
  }, [toast, show]);
  const anim = useAnimatedStyle(() => ({ opacity: show.value, transform: [{ translateY: (1 - show.value) * 16 }] }));
  // Always mounted, so the animation has a view to run on from the first frame.
  return (
    <Animated.View pointerEvents="none" accessibilityLiveRegion="polite"
      style={[s.wrap, anim, { bottom: insets.bottom + 24, backgroundColor: t.accent }]}>
      <Text style={[s.text, { color: t.onAccent }]}>{toast?.text}</Text>
    </Animated.View>
  );
}

const s = StyleSheet.create({
  wrap: { position: 'absolute', alignSelf: 'center', paddingVertical: 11, paddingHorizontal: 18, borderRadius: radius.md, maxWidth: '88%' },
  text: { fontSize: 15, fontWeight: '500', textAlign: 'center' },
});
