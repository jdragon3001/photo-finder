import { useEffect } from 'react';
import { Linking, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import * as SplashScreen from 'expo-splash-screen';
import Animated, { FadeIn } from 'react-native-reanimated';
import { start, useFinder } from './src/finder/store';
import { Home } from './src/ui/screens/Home';
import { Welcome } from './src/ui/screens/Welcome';
import { Toast } from './src/ui/parts/Toast';
import { useTheme } from './src/ui/theme';

// Fails only when the splash is already gone, which is fine.
SplashScreen.preventAutoHideAsync().catch(() => undefined);

export default function App() {
  const t = useTheme();
  const loaded = useFinder(s => s.loaded);
  const onboarded = useFinder(s => s.onboarded);

  useEffect(() => {
    start().finally(() => SplashScreen.hideAsync().catch(() => undefined));  // already hidden is fine
    if (!__DEV__ && !process.env.EXPO_PUBLIC_SELFTEST) return;
    // Test hook: photofinder://selftest scans the whole library and writes Documents/selftest.json.
    const go = async (url?: string | null) => {
      if (!url?.includes('selftest')) return;
      const { runSelftest } = await import('./src/dev/selftest');
      const limit = Number(/limit=(\d+)/.exec(url)?.[1] ?? 0) || Infinity;
      runSelftest(() => {}, limit).catch(e => {
        // A dev-only test hook: the log is where its runner looks.
        console.warn('selftest failed', e);
      });
    };
    Linking.getInitialURL().then(go);
    const sub = Linking.addEventListener('url', e => go(e.url));
    return () => sub.remove();
  }, []);

  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: t.bg }}>
      <SafeAreaProvider>
        <StatusBar style="auto" />
        {loaded && (
          <Animated.View key={onboarded ? 'home' : 'welcome'} entering={FadeIn.duration(250)} style={{ flex: 1 }}>
            {onboarded ? <Home /> : <Welcome />}
          </Animated.View>
        )}
        {!loaded && <View style={{ flex: 1 }} />}
        <Toast />
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
