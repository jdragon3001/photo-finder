// Section 2: photo access, and the scan of the whole camera roll with a live look at each photo.
import { useEffect } from 'react';
import { Linking, Platform, StyleSheet, Text, View } from 'react-native';
import Animated, {
  Easing, FadeIn, FadeOut, useAnimatedStyle, useSharedValue, withRepeat, withTiming, ZoomIn,
} from 'react-native-reanimated';
import { Image } from 'expo-image';
import { ScanFace } from 'lucide-react-native';
import { pickMorePhotos } from '../../library/cameraRoll';
import { refreshLibrary, requestAccess, scan, pauseScan, todo, useFinder, type ScanState } from '../../finder/store';
import { Button } from './Button';
import { radius, type as tp, useTheme } from '../theme';

const n = (x: number) => x.toLocaleString();

export function CameraRoll() {
  const t = useTheme();
  const access = useFinder(s => s.access);
  const total = useFinder(s => s.library.length);
  useFinder(s => s.scannedCount);  // re-render as photos are scanned
  const scanState = useFinder(s => s.scan);
  const left = todo().length;  // photos that couldn't be read wait for the next launch, so they aren't counted

  let body: React.ReactNode;
  if (access === 'undetermined') {
    body = (
      <>
        <Text style={[tp.body, { color: t.ink }]}>Photo Finder looks at every photo on this phone to find the ones you’re in. They never leave your phone.</Text>
        <Button testID="allow-photos" kind="primary" label="Allow photo access" onPress={requestAccess} style={{ marginTop: 14 }} />
      </>
    );
  } else if (access === 'none') {
    body = (
      <>
        <Text style={[tp.body, { color: t.ink }]}>Photo access is off, so there’s nothing to search yet.</Text>
        <Button label="Turn it on in Settings" onPress={() => Linking.openSettings()} style={{ marginTop: 14 }} />
      </>
    );
  } else {
    body = (
      <>
        <View style={s.stats}>
          <Text style={[s.count, { color: t.ink }]} testID="library-count">{n(total)} photos</Text>
          {access === 'limited' && <Text style={[tp.small, { color: t.mute }]}>that you picked</Text>}
        </View>
        {scanState.running ? <Scanning scan={scanState} /> : (
          <Text style={[tp.small, { color: t.mute, marginTop: 4 }]} testID="scan-status">
            {left === 0 ? 'All photos scanned. New photos are picked up whenever you open the app.'
              : `${n(left)} left to scan.`}
            {scanState.failed > 0 && ` ${n(scanState.failed)} couldn't be read.`}
          </Text>
        )}
        {(scanState.running || left > 0 || (access === 'limited' && Platform.OS === 'ios')) && <View style={s.actions}>
          {scanState.running
            ? <Button label="Pause" onPress={pauseScan} style={{ flex: 1 }} />
            : left > 0 && <Button testID="scan" kind="primary" label="Scan" onPress={scan} style={{ flex: 1 }} />}
          {access === 'limited' && Platform.OS === 'ios' && (
            <Button label="Choose more" onPress={async () => { await pickMorePhotos(); await refreshLibrary(); }} style={{ flex: 1 }} />
          )}
        </View>}
      </>
    );
  }
  return (
    <View>
      <Text style={[tp.label, { color: t.mute, marginTop: 28 }]}>2 · Your camera roll</Text>
      <View style={[s.card, { backgroundColor: t.card, borderColor: t.line }]}>{body}</View>
    </View>
  );
}

function Scanning({ scan: sc }: { scan: ScanState }) {
  const t = useTheme();
  const progress = useSharedValue(0);
  useEffect(() => {
    progress.set(withTiming(sc.total ? sc.done / sc.total : 0, { duration: 400, easing: Easing.out(Easing.cubic) }));
  }, [sc.done, sc.total, progress]);
  const bar = useAnimatedStyle(() => ({ width: `${progress.value * 100}%` }));
  const perPhoto = sc.msPerPhoto;
  const mins = perPhoto && sc.done >= 4 ? Math.ceil(((sc.total - sc.done) * perPhoto) / 60000) : 0;
  return (
    <View>
      {sc.current && <LiveScan current={sc.current} />}
      <View style={[s.bar, { backgroundColor: t.line }]}>
        <Animated.View style={[s.fill, { backgroundColor: t.accent }, bar]} />
      </View>
      <Text style={[tp.small, { color: t.mute, marginTop: 8 }]} testID="scan-progress">
        Scanning {n(sc.done)} of {n(sc.total)}{mins ? ` · about ${mins < 60 ? `${mins} min` : `${Math.round(mins / 6) / 10} h`} left` : ''}
      </Text>
      <Text style={[tp.small, { color: t.mute }]} testID="scan-hint">
        {!sc.background ? 'Keep Photo Finder open while it scans. It picks up where it left off.'
          : Platform.OS === 'ios' ? 'You can leave the app. It keeps scanning and shows its progress on your Lock Screen.'
          : 'You can leave the app. It keeps scanning and shows its progress in a notification.'}
      </Text>
    </View>
  );
}

/** The photo being read, a gold line sweeping it, and a box on every face found: green for you. */
function LiveScan({ current }: { current: NonNullable<ScanState['current']> }) {
  const t = useTheme();
  const sweep = useSharedValue(0);
  useEffect(() => {
    sweep.set(0);
    sweep.set(withRepeat(withTiming(1, { duration: 1100, easing: Easing.inOut(Easing.quad) }), -1, false));
  }, [sweep]);
  const W = Math.min(300, 170 * current.aspect);
  const H = W / current.aspect;
  const line = useAnimatedStyle(() => ({ transform: [{ translateX: sweep.value * (W + 8) - 4 }], opacity: 1 - sweep.value * 0.4 }));
  return (
    <View style={s.liveWrap}>
      <Animated.View key={current.id} entering={FadeIn.duration(220)} exiting={FadeOut.duration(220)}
        style={[s.live, { width: W, height: H, backgroundColor: t.line }]}>
        <Image source={{ uri: current.id }} style={StyleSheet.absoluteFill} contentFit="fill" recyclingKey={current.id} />
        {current.boxes.map((b, i) => (
          <Animated.View key={i} entering={ZoomIn.delay(60 + i * 40).springify().damping(15)}
            style={[s.face, {
              left: b[0] * W, top: b[1] * H, width: (b[2] - b[0]) * W, height: (b[3] - b[1]) * H,
              borderColor: i === current.you ? t.good : 'rgba(255,255,255,0.9)', borderWidth: i === current.you ? 2.5 : 1.5,
            }]} />
        ))}
        {current.you >= 0 && (
          <Animated.View entering={ZoomIn.springify().damping(12)} style={[s.youTag, { backgroundColor: t.good }]}>
            <ScanFace size={12} color="#fff" />
            <Text style={s.youText}>You</Text>
          </Animated.View>
        )}
        <Animated.View style={[s.sweep, line]}>
          <View style={[s.sweepGlow, { backgroundColor: t.gold }]} />
          <View style={[s.sweepLine, { backgroundColor: t.gold }]} />
        </Animated.View>
      </Animated.View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { borderWidth: 1, borderRadius: radius.lg, padding: 16, marginTop: 12 },
  stats: { flexDirection: 'row', alignItems: 'baseline', gap: 6 },
  count: { fontSize: 22, fontWeight: '700', letterSpacing: -0.5 },
  actions: { flexDirection: 'row', gap: 10, marginTop: 14 },
  bar: { height: 4, borderRadius: 2, overflow: 'hidden', marginTop: 14 },
  fill: { height: '100%', borderRadius: 2 },
  liveWrap: { alignItems: 'center', marginTop: 14 },
  live: { borderRadius: radius.md, overflow: 'hidden' },
  face: { position: 'absolute', borderRadius: 5 },
  youTag: { position: 'absolute', right: 8, bottom: 8, flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 99, paddingHorizontal: 8, paddingVertical: 4 },
  youText: { color: '#fff', fontSize: 12, fontWeight: '700' },
  sweep: { position: 'absolute', top: 0, bottom: 0, left: -40, width: 44, flexDirection: 'row' },
  sweepGlow: { flex: 1, opacity: 0.22 },
  sweepLine: { width: 3, shadowColor: '#f59e0b', shadowOpacity: 1, shadowRadius: 8, shadowOffset: { width: 0, height: 0 } },
});
