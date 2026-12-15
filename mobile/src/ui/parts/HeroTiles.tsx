// The web hero, on a phone: a tilted wall of photos, a gold scan sweeps across, and the photos you're in lift out.
import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, {
  Easing, interpolate, useAnimatedStyle, useSharedValue, withRepeat, withTiming, type SharedValue,
} from 'react-native-reanimated';
import Svg, { Circle, Path } from 'react-native-svg';
import { useTheme } from '../theme';

type Person = [cx: number, cy: number, r: number, skin: string, shirt: string];
const TILES: { bg: string; people: Person[]; me?: number }[] = [
  { bg: '#fde68a', people: [[30, 40, 10, '#8d5524', '#be123c'], [66, 44, 9, '#e0ac69', '#b45309']] },
  { bg: '#fecdd3', people: [[34, 44, 10, '#c68642', '#1d4ed8'], [70, 42, 9, '#8d5524', '#0f766e']], me: 0 },
  { bg: '#bae6fd', people: [[26, 46, 8, '#a16e4b', '#0f766e'], [52, 40, 9, '#6b4226', '#7c3aed'], [78, 46, 8, '#e0ac69', '#9d174d']] },
  { bg: '#ccfbf1', people: [[40, 44, 11, '#e0ac69', '#7c3aed'], [72, 48, 8, '#8d5524', '#be123c']] },
  { bg: '#fed7aa', people: [[30, 46, 9, '#6b4226', '#be123c'], [56, 40, 10, '#c68642', '#1d4ed8'], [80, 48, 8, '#e0ac69', '#0f766e']], me: 1 },
  { bg: '#e9d5ff', people: [[52, 44, 12, '#a16e4b', '#b45309']] },
  { bg: '#fbcfe8', people: [[30, 44, 9, '#c68642', '#0f766e'], [56, 40, 10, '#8d5524', '#7c3aed'], [80, 46, 7, '#e0ac69', '#be123c']] },
  { bg: '#d9f99d', people: [[48, 42, 11, '#e0ac69', '#1d4ed8']] },
  { bg: '#fef3c7', people: [[28, 44, 9, '#a16e4b', '#1d4ed8'], [60, 40, 10, '#c68642', '#0f766e']], me: 1 },
];
const SIZE = 84, GAP = 12, CYCLE = 6200;

export function HeroTiles() {
  const t = useTheme();
  const clock = useSharedValue(0);
  useEffect(() => {
    clock.value = withRepeat(withTiming(1, { duration: CYCLE, easing: Easing.linear }), -1, false);
  }, [clock]);
  const span = 3 * SIZE + 2 * GAP;
  const beam = useAnimatedStyle(() => ({
    opacity: interpolate(clock.value, [0, 0.03, 0.36, 0.4], [0, 1, 1, 0], 'clamp'),
    transform: [{ translateX: interpolate(clock.value, [0, 0.4], [-60, span + 20], 'clamp') }],
  }));
  return (
    <View style={s.stage} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={[s.floor, { backgroundColor: t.gold }]} />
      <View style={[s.iso, { width: span, height: span }]}>
        {TILES.map((tile, i) => <Tile key={i} i={i} tile={tile} clock={clock} good={t.good} />)}
        <View style={[StyleSheet.absoluteFill, s.beamClip]}>
          <Animated.View style={[s.beam, beam]}>
            <View style={[s.beamGlow, { backgroundColor: t.gold }]} />
            <View style={[s.beamLine, { backgroundColor: t.gold }]} />
          </Animated.View>
        </View>
      </View>
    </View>
  );
}

function Tile({ i, tile, clock, good }: { i: number; tile: (typeof TILES)[number]; clock: SharedValue<number>; good: string }) {
  const col = i % 3, row = Math.floor(i / 3);
  // The beam crosses each column at its own moment; matched photos rise and stay up for a while.
  const hit = 0.06 + col * 0.11;
  const me = tile.me !== undefined;
  const lift = useAnimatedStyle(() => {
    const up = me ? interpolate(clock.value, [hit, hit + 0.07, 0.68 + row * 0.02, 0.76 + row * 0.02], [0, 1, 1, 0], 'clamp') : 0;
    const blink = interpolate(clock.value, [hit - 0.01, hit + 0.02, hit + 0.12], [0, 1, 0], 'clamp');
    return {
      transform: [{ translateX: -9 * up }, { translateY: -9 * up }, { scale: 1 + 0.04 * up + 0.015 * blink }],
      shadowOpacity: 0.28 * up,
    };
  });
  const ring = useAnimatedStyle(() => ({
    opacity: me ? interpolate(clock.value, [hit + 0.02, hit + 0.08, 0.66 + row * 0.02, 0.74 + row * 0.02], [0, 1, 1, 0], 'clamp') : 0,
  }));
  const box = useAnimatedStyle(() => ({
    opacity: interpolate(clock.value, [hit - 0.01, hit + 0.02, me ? 0.66 + row * 0.02 : hit + 0.14, me ? 0.72 + row * 0.02 : hit + 0.18], [0, 1, 1, 0], 'clamp'),
  }));
  const p = tile.people[tile.me ?? 0];
  const scale = SIZE / 104;
  return (
    <Animated.View style={[s.tile, { left: col * (SIZE + GAP), top: row * (SIZE + GAP), backgroundColor: tile.bg }, lift]}>
      <Svg width={SIZE} height={SIZE} viewBox="0 0 104 104">
        {tile.people.map(([cx, cy, r, skin, shirt], k) => (
          <Path key={`b${k}`} d={`M${cx - r * 1.7} ${cy + r * 3.2} Q${cx} ${cy + r * 0.2} ${cx + r * 1.7} ${cy + r * 3.2}Z`} fill={shirt} />
        ))}
        {tile.people.map(([cx, cy, r, skin], k) => <Circle key={`h${k}`} cx={cx} cy={cy} r={r} fill={skin} />)}
      </Svg>
      <Animated.View style={[s.faceBox, box, {
        left: (p[0] - p[2] * 1.5) * scale, top: (p[1] - p[2] * 1.6) * scale, width: p[2] * 3 * scale, height: p[2] * 3.2 * scale,
        borderColor: me ? good : '#fff',
      }]} />
      <Animated.View style={[s.ring, { borderColor: good }, ring]} />
      {me && (
        <Animated.View style={[s.tag, { backgroundColor: good }, ring]}>
          <Text style={s.tagText}>You · {94 + (i % 4)}%</Text>
        </Animated.View>
      )}
    </Animated.View>
  );
}

const s = StyleSheet.create({
  stage: { height: 300, alignItems: 'center', justifyContent: 'center', marginVertical: 4 },
  floor: { position: 'absolute', width: 300, height: 200, borderRadius: 150, opacity: 0.12, transform: [{ scaleY: 0.7 }] },
  iso: { transform: [{ perspective: 1200 }, { rotateX: '52deg' }, { rotateZ: '-45deg' }, { scale: 0.95 }] },
  tile: {
    position: 'absolute', width: SIZE, height: SIZE, borderRadius: 10, overflow: 'visible',
    shadowColor: '#000', shadowOffset: { width: 8, height: 10 }, shadowRadius: 10, shadowOpacity: 0,
  },
  faceBox: { position: 'absolute', borderWidth: 2, borderRadius: 5 },
  ring: { position: 'absolute', left: -3, top: -3, right: -3, bottom: -3, borderRadius: 12, borderWidth: 3 },
  tag: { position: 'absolute', right: 5, bottom: 5, borderRadius: 99, paddingHorizontal: 5, paddingVertical: 3 },
  tagText: { color: '#fff', fontSize: 8.5, fontWeight: '700' },
  beamClip: { overflow: 'hidden', borderRadius: 14, margin: -14 },
  beam: { position: 'absolute', top: 0, bottom: 0, width: 60, flexDirection: 'row', alignItems: 'stretch' },
  beamGlow: { flex: 1, opacity: 0.18 },
  beamLine: { width: 3, shadowColor: '#f59e0b', shadowOpacity: 0.9, shadowRadius: 8, shadowOffset: { width: 0, height: 0 } },
});
