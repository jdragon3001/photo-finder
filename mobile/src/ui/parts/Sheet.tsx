import { useRef } from 'react';
import { Modal, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, SlideInDown } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { radius, useTheme } from '../theme';

export type SheetAction = { label: string; icon: React.ReactNode; onPress: () => void; testID?: string };

/** A short list of choices that slides up from the bottom. */
export function Sheet({ open, title, actions, onClose }: { open: boolean; title: string; actions: SheetAction[]; onClose: () => void }) {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  // iOS cannot show a picker or alert while this sheet is still closing, so the choice runs once it has gone.
  const chosen = useRef<(() => void) | null>(null);
  const runChosen = () => { const f = chosen.current; chosen.current = null; f?.(); };
  const pick = (a: SheetAction) => {
    chosen.current = a.onPress;
    onClose();
    if (Platform.OS !== 'ios') runChosen();
  };
  return (
    <Modal visible={open} transparent animationType="none" onRequestClose={onClose} onDismiss={runChosen} statusBarTranslucent>
      {open && (
        <View style={StyleSheet.absoluteFill}>
          <Animated.View entering={FadeIn.duration(180)} style={[StyleSheet.absoluteFill, { backgroundColor: t.scrim }]}>
            <Pressable style={StyleSheet.absoluteFill} onPress={onClose} accessibilityLabel="Close" />
          </Animated.View>
          <Animated.View entering={SlideInDown.springify().damping(22).stiffness(220)}
            style={[s.sheet, { backgroundColor: t.card, paddingBottom: insets.bottom + 12 }]}>
            <View style={[s.grip, { backgroundColor: t.line }]} />
            <Text style={[s.title, { color: t.mute }]}>{title}</Text>
            {actions.map(a => (
              <Pressable key={a.label} testID={a.testID} accessibilityRole="button" onPress={() => pick(a)}
                style={({ pressed }) => [s.row, { borderColor: t.line, backgroundColor: pressed ? t.line : 'transparent' }]}>
                {a.icon}
                <Text style={[s.label, { color: t.ink }]}>{a.label}</Text>
              </Pressable>
            ))}
          </Animated.View>
        </View>
      )}
    </Modal>
  );
}

const s = StyleSheet.create({
  sheet: { position: 'absolute', left: 0, right: 0, bottom: 0, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, paddingHorizontal: 16, paddingTop: 8 },
  grip: { alignSelf: 'center', width: 36, height: 5, borderRadius: 3, marginBottom: 12 },
  title: { fontSize: 13, fontWeight: '600', textAlign: 'center', marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 16, paddingHorizontal: 8, borderTopWidth: StyleSheet.hairlineWidth, borderRadius: 10 },
  label: { fontSize: 17, fontWeight: '500' },
});
