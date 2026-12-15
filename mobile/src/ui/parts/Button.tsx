import { Pressable, StyleSheet, Text, View, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { tick } from '../haptics';
import { radius, useTheme } from '../theme';

type Props = {
  label: string;
  onPress: () => void;
  kind?: 'primary' | 'plain';
  icon?: React.ReactNode;
  disabled?: boolean;
  style?: ViewStyle;
  testID?: string;
};

/** A button that gives under the finger, as the web buttons lift under the mouse. */
export function Button({ label, onPress, kind = 'plain', icon, disabled, style, testID }: Props) {
  const t = useTheme();
  const scale = useSharedValue(1);
  const anim = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  const primary = kind === 'primary';
  return (
    <Animated.View style={[anim, style, disabled && { opacity: 0.4 }]}>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={label}
        disabled={disabled}
        onPressIn={() => { scale.set(withSpring(0.96, { damping: 18, stiffness: 400 })); }}
        onPressOut={() => { scale.set(withSpring(1, { damping: 14, stiffness: 300 })); }}
        onPress={() => { tick(); onPress(); }}
        style={[s.base, { backgroundColor: primary ? t.accent : t.card, borderColor: primary ? t.accent : t.line }]}
      >
        <View style={s.row}>
          {icon}
          <Text style={[s.label, { color: primary ? t.onAccent : t.ink }]}>{label}</Text>
        </View>
      </Pressable>
    </Animated.View>
  );
}

const s = StyleSheet.create({
  base: { borderRadius: radius.md, borderWidth: 1, paddingVertical: 13, paddingHorizontal: 18, alignItems: 'center' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  label: { fontSize: 16, fontWeight: '600' },
});
