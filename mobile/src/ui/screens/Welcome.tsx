import { ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Check } from 'lucide-react-native';
import { finishOnboarding } from '../../finder/store';
import { Button } from '../parts/Button';
import { HeroTiles } from '../parts/HeroTiles';
import { Logo } from '../parts/Logo';
import { type as tp, useTheme } from '../theme';

const PROMISES = ['No sign-up', 'No data collected', 'Runs on your phone'];

export function Welcome() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const rise = (n: number) => FadeInDown.delay(80 + n * 90).springify().damping(20).stiffness(140);
  return (
    <ScrollView style={{ backgroundColor: t.bg }} contentContainerStyle={[s.page, { paddingTop: insets.top + 12, paddingBottom: insets.bottom + 24 }]}>
      <Animated.View entering={rise(0)} style={s.brand}>
        <Logo size={26} color={t.orange} />
        <Text style={[s.brandText, { color: t.ink }]}>Photo Finder</Text>
      </Animated.View>
      <Animated.View entering={rise(1)}>
        <HeroTiles />
      </Animated.View>
      <Animated.Text entering={rise(2)} style={[tp.hero, { color: t.ink }]} accessibilityRole="header">
        Find every photo{'\n'}<Text style={{ color: t.orange }}>you’re in.</Text>
      </Animated.Text>
      <Animated.Text entering={rise(3)} style={[s.lede, { color: t.mute }]}>
        Came back from a wedding or a trip with 5,000 photos? Show Photo Finder a few pictures of your face and it
        pulls out every photo in your camera roll with you in it. Even when you’re in the background.
      </Animated.Text>
      <Animated.View entering={rise(4)}>
        <Button testID="start" kind="primary" label="Start finding →" onPress={finishOnboarding}
          style={{ marginTop: 22 }} />
        <View style={s.promises}>
          {PROMISES.map(p => (
            <View key={p} style={s.promise}>
              <Check size={15} color={t.good} strokeWidth={2.5} />
              <Text style={[s.promiseText, { color: t.ink }]}>{p}</Text>
            </View>
          ))}
        </View>
      </Animated.View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  page: { paddingHorizontal: 24 },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  brandText: { fontSize: 17, fontWeight: '700', letterSpacing: -0.3 },
  lede: { fontSize: 17, lineHeight: 25, marginTop: 14 },
  promises: { flexDirection: 'row', flexWrap: 'wrap', gap: 14, marginTop: 18, justifyContent: 'center' },
  promise: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  promiseText: { fontSize: 13, fontWeight: '500' },
});
