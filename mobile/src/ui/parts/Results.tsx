// The found photos: count, the loose-to-strict slider, favorites, and the grid.
import { memo } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, useAnimatedStyle, useSharedValue, withSequence, withSpring } from 'react-native-reanimated';
import Slider from '@react-native-community/slider';
import { Image } from 'expo-image';
import { tick, tap } from '../haptics';
import { Heart } from 'lucide-react-native';
import { LOOSEST, STRICTEST, percent } from '../../faces/fingerprints';
import { setThreshold, toggleFavorite, useFinder } from '../../finder/store';
import type { Match } from '../../faces/matching';
import { radius, type as tp, useTheme } from '../theme';

export type Filter = 'all' | 'favorites';

export function ResultsBar({ count, filter, onFilter, onSave, saveLabel }: {
  count: number; filter: Filter; onFilter: (f: Filter) => void; onSave: () => void; saveLabel: string;
}) {
  const t = useTheme();
  const threshold = useFinder(s => s.threshold);
  const favCount = useFinder(s => s.favorites.size);
  return (
    <View style={[s.bar, { borderColor: t.line }]}>
      <View style={s.barTop}>
        <Text style={[s.count, { color: t.ink }]} testID="match-count">
          {count.toLocaleString()} photo{count === 1 ? '' : 's'} {filter === 'favorites' ? 'in favorites' : 'of you'}
        </Text>
        <Pressable onPress={onSave} disabled={!count} hitSlop={8} accessibilityRole="button" testID="save">
          <Text style={[s.save, { color: count ? t.orange : t.mute }]}>{saveLabel}</Text>
        </Pressable>
      </View>
      <View style={s.sliderRow}>
        <Text style={[tp.small, { color: t.mute }]}>Loose</Text>
        <Slider
          testID="strictness"
          accessibilityLabel="How strict matching is"
          style={{ flex: 1, height: 36 }}
          minimumValue={LOOSEST} maximumValue={STRICTEST} step={0.01}
          value={threshold}
          onValueChange={v => setThreshold(Math.round(v * 100) / 100)}
          onSlidingComplete={() => tick()}
          minimumTrackTintColor={t.ink} maximumTrackTintColor={t.line} thumbTintColor={t.card}
        />
        <Text style={[tp.small, { color: t.mute }]}>Strict</Text>
      </View>
      <View style={[s.tabs, { backgroundColor: t.line }]}>
        {(['all', 'favorites'] as const).map(f => (
          <Pressable key={f} onPress={() => { tick(); onFilter(f); }} testID={`filter-${f}`}
            style={[s.tab, filter === f && { backgroundColor: t.card }]} accessibilityRole="tab" accessibilityState={{ selected: filter === f }}>
            <Text style={[s.tabText, { color: filter === f ? t.ink : t.mute }]}>
              {f === 'all' ? 'All' : `Favorites${favCount ? ` · ${favCount}` : ''}`}
            </Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

export const Tile = memo(function Tile({ match, size, index, onOpen }: { match: Match; size: number; index: number; onOpen: (i: number) => void }) {
  const t = useTheme();
  const fav = useFinder(s => s.favorites.has(match.id));
  const pop = useSharedValue(1);
  const heart = useAnimatedStyle(() => ({ transform: [{ scale: pop.value }] }));
  return (
    <Pressable onPress={() => onOpen(index)} style={{ width: size, height: size, padding: 1.5 }} testID={`tile-${index}`}
      accessibilityRole="imagebutton" accessibilityLabel={`Photo, ${percent(match.score)}% match`}>
      <View style={[s.tile, { backgroundColor: t.line }]}>
        <Image source={{ uri: match.id }} style={StyleSheet.absoluteFill} contentFit="cover" recyclingKey={match.id}
          transition={200} cachePolicy="memory-disk" />
        <View style={s.score}><Text style={s.scoreText}>{percent(match.score)}%</Text></View>
        <Pressable hitSlop={6} style={s.favWrap} accessibilityLabel={fav ? 'Remove from favorites' : 'Add to favorites'}
          onPress={async () => {
            pop.set(withSequence(withSpring(1.35, { damping: 6, stiffness: 500 }), withSpring(1, { damping: 10 })));
            const on = await toggleFavorite(match.id);
            tap(on);
          }}>
          <Animated.View style={[s.fav, heart, !fav && { opacity: 0.85 }]}>
            <Heart size={15} color={fav ? '#f43f5e' : '#fff'} fill={fav ? '#f43f5e' : 'transparent'} strokeWidth={2.2} />
          </Animated.View>
        </Pressable>
      </View>
    </Pressable>
  );
});

export function Empty({ text }: { text: string }) {
  const t = useTheme();
  return (
    <Animated.Text entering={FadeIn} style={[tp.body, s.empty, { color: t.mute }]} testID="empty">{text}</Animated.Text>
  );
}

const s = StyleSheet.create({
  bar: { borderTopWidth: StyleSheet.hairlineWidth, paddingTop: 18, marginTop: 28, marginBottom: 10 },
  barTop: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between' },
  count: { fontSize: 22, fontWeight: '700', letterSpacing: -0.5 },
  save: { fontSize: 15, fontWeight: '600' },
  sliderRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 6 },
  tabs: { flexDirection: 'row', borderRadius: 10, padding: 3, marginTop: 6 },
  tab: { flex: 1, paddingVertical: 7, borderRadius: 8, alignItems: 'center' },
  tabText: { fontSize: 14, fontWeight: '600' },
  tile: { flex: 1, borderRadius: 6, overflow: 'hidden' },
  score: { position: 'absolute', left: 6, bottom: 6, borderRadius: radius.pill, backgroundColor: 'rgba(0,0,0,0.55)', paddingHorizontal: 6, paddingVertical: 2 },
  scoreText: { color: '#fff', fontSize: 11, fontWeight: '600' },
  favWrap: { position: 'absolute', top: 5, right: 5 },
  fav: { width: 28, height: 28, borderRadius: 14, backgroundColor: 'rgba(0,0,0,0.4)', alignItems: 'center', justifyContent: 'center' },
  empty: { textAlign: 'center', paddingVertical: 56, paddingHorizontal: 24 },
});
