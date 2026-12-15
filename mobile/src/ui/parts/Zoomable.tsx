// A photo you can pinch, pan and double-tap to zoom.
import { useEffect } from 'react';
import { StyleSheet } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring, runOnJS } from 'react-native-reanimated';
import { GestureDetector, usePanGesture, usePinchGesture, useSimultaneousGestures, useTapGesture, useExclusiveGestures } from 'react-native-gesture-handler';
import { Image } from 'expo-image';

const SPRING = { damping: 22, stiffness: 220 };

export function Zoomable({ uri, width, height, active, onZoomChange, onSingleTap }: {
  uri: string; width: number; height: number; active: boolean;
  onZoomChange: (zoomed: boolean) => void; onSingleTap: () => void;
}) {
  const scale = useSharedValue(1), saved = useSharedValue(1);
  const x = useSharedValue(0), y = useSharedValue(0), sx = useSharedValue(0), sy = useSharedValue(0);
  const zoomed = useSharedValue(false);

  // Leaving a photo resets its zoom.
  useEffect(() => {
    if (!active) { scale.set(1); saved.set(1); x.set(0); y.set(0); zoomed.set(false); }
  }, [active, scale, saved, x, y, zoomed]);

  const clamp = (v: number, max: number) => { 'worklet'; return Math.min(max, Math.max(-max, v)); };
  const settle = () => {
    'worklet';
    if (scale.value < 1.02) {
      scale.set(withSpring(1, SPRING)); x.set(withSpring(0, SPRING)); y.set(withSpring(0, SPRING));
      saved.set(1);
      if (zoomed.value) { zoomed.set(false); runOnJS(onZoomChange)(false); }
      return;
    }
    if (scale.value > 5) scale.set(withSpring(5, SPRING));
    const s = Math.min(scale.value, 5);
    saved.set(s);
    x.set(withSpring(clamp(x.value, (width * (s - 1)) / 2), SPRING));
    y.set(withSpring(clamp(y.value, (height * (s - 1)) / 2), SPRING));
    if (!zoomed.value) { zoomed.set(true); runOnJS(onZoomChange)(true); }
  };

  const pinch = usePinchGesture({
    onActivate: () => { 'worklet'; sx.set(x.value); sy.set(y.value); },
    onUpdate: e => { 'worklet'; scale.set(Math.max(0.8, saved.value * e.scale)); },
    onDeactivate: () => { 'worklet'; settle(); },
  });
  const pan = usePanGesture({
    enabled: zoomed,
    onActivate: () => { 'worklet'; sx.set(x.value); sy.set(y.value); },
    onUpdate: e => { 'worklet'; x.set(sx.value + e.translationX); y.set(sy.value + e.translationY); },
    onDeactivate: () => { 'worklet'; settle(); },
  });
  const doubleTap = useTapGesture({
    numberOfTaps: 2,
    maxDistance: 12,
    onActivate: e => {
      'worklet';
      if (scale.value > 1.05) { scale.set(1.01); settle(); return; }
      const s = 2.5;
      saved.set(s);
      scale.set(withSpring(s, SPRING));
      x.set(withSpring(clamp((width / 2 - e.x) * (s - 1), (width * (s - 1)) / 2), SPRING));
      y.set(withSpring(clamp((height / 2 - e.y) * (s - 1), (height * (s - 1)) / 2), SPRING));
      if (!zoomed.value) { zoomed.set(true); runOnJS(onZoomChange)(true); }
    },
  });
  // A finger that travels is a swipe to the next photo, not a tap: on Android a tap would swallow it.
  const singleTap = useTapGesture({ maxDistance: 12, onActivate: () => { 'worklet'; runOnJS(onSingleTap)(); } });
  const gesture = useSimultaneousGestures(pinch, pan, useExclusiveGestures(doubleTap, singleTap));

  const style = useAnimatedStyle(() => ({
    transform: [{ translateX: x.value }, { translateY: y.value }, { scale: scale.value }],
  }));
  return (
    <GestureDetector gesture={gesture}>
      <Animated.View style={[{ width, height }, style]}>
        <Image source={{ uri }} style={StyleSheet.absoluteFill} contentFit="contain" recyclingKey={uri} transition={150} />
      </Animated.View>
    </GestureDetector>
  );
}
