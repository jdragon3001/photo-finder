// The one main screen: your face, your camera roll, then every photo you're in.
import { useCallback, useMemo, useState } from 'react';
import { Alert, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { FlashList } from '@shopify/flash-list';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { tick, done } from '../haptics';
import { Ellipsis, RotateCcw, Share as ShareIcon } from 'lucide-react-native';
import { matchesAbove, type Match } from '../../faces/matching';
import { startOver, toast, useFinder } from '../../finder/store';
import { ALBUM, FAVORITES_ALBUM, addToAlbum, canUseAlbums, share } from '../../library/saving';
import { CameraRoll } from '../parts/CameraRoll';
import { Logo } from '../parts/Logo';
import { Empty, ResultsBar, Tile, type Filter } from '../parts/Results';
import { Sheet } from '../parts/Sheet';
import { YourFace } from '../parts/YourFace';
import { useTheme } from '../theme';
import { Viewer } from './Viewer';

const COLUMNS = 3;
const PAD = 20;

export function Home() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const scores = useFinder(s => s.scores);
  const version = useFinder(s => s.scoresVersion);
  const threshold = useFinder(s => s.threshold);
  const favorites = useFinder(s => s.favorites);
  const hasRefs = useFinder(s => s.refs.length > 0);
  const scanned = useFinder(s => s.scannedCount);
  const [filter, setFilter] = useState<Filter>('all');
  // The viewer keeps the list as it was when opened, so photos don't reorder under your finger.
  const [viewing, setViewing] = useState<{ list: Match[]; index: number } | null>(null);
  const [menu, setMenu] = useState(false);

  // Scores are updated in place while scanning; the version says when.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const all = useMemo(() => matchesAbove(scores, threshold), [scores, threshold, version]);
  const matches = useMemo(() => (filter === 'all' ? all : all.filter(m => favorites.has(m.id))), [all, filter, favorites]);
  const size = (width - PAD * 2) / COLUMNS;
  const onOpen = useCallback((i: number) => { tick(); setViewing({ list: matches, index: i }); }, [matches]);

  const save = async () => {
    const ids = matches.map(m => m.id);
    if (!canUseAlbums) { share(ids).catch(() => toast("Couldn't share those photos")); return; }
    const album = filter === 'favorites' ? FAVORITES_ALBUM : ALBUM;
    try {
      await addToAlbum(album, ids);
      done();
      toast(`Saved ${ids.length.toLocaleString()} to the “${album}” album`);
    } catch {
      toast("Couldn't make the album. Check Photos access in Settings.");
    }
  };

  const empty = !hasRefs ? 'Add photos of you above to see your matches.'
    : scanned === 0 ? 'Scan your camera roll to see your matches.'
    : filter === 'favorites' ? 'Tap the heart on a photo to keep it here.'
    : 'No matches at this setting. Slide toward Loose.';

  const header = (
    <View>
      <View style={[s.brand, { paddingTop: insets.top + 8 }]}>
        <Logo size={24} color={t.orange} />
        <Text style={[s.brandText, { color: t.ink }]}>Photo Finder</Text>
        <View style={{ flex: 1 }} />
        <Pressable onPress={() => setMenu(true)} hitSlop={10} accessibilityLabel="More" testID="menu">
          <Ellipsis size={24} color={t.mute} />
        </Pressable>
      </View>
      <YourFace />
      <CameraRoll />
      {hasRefs && scanned > 0 ? (
        <ResultsBar count={matches.length} filter={filter} onFilter={setFilter} onSave={save}
          saveLabel={canUseAlbums ? 'Save to album' : 'Share all'} />
      ) : <View style={[s.rule, { borderColor: t.line }]} />}
      {matches.length === 0 && <Empty text={empty} />}
    </View>
  );

  return (
    <View style={{ flex: 1, backgroundColor: t.bg }}>
      <FlashList<Match>
        data={matches}
        numColumns={COLUMNS}
        keyExtractor={m => m.id}
        extraData={size}
        ListHeaderComponent={header}
        contentContainerStyle={{ paddingHorizontal: PAD, paddingBottom: insets.bottom + 40 }}
        renderItem={({ item, index }) => <Tile match={item} size={size} index={index} onOpen={onOpen} />}
        showsVerticalScrollIndicator={false}
        testID="home"
      />
      <View pointerEvents="none" style={[s.statusBar, { height: insets.top, backgroundColor: t.bg }]} />
      <Viewer matches={viewing?.list ?? []} index={viewing?.index ?? null} onClose={() => setViewing(null)} />
      <Sheet open={menu} title="Photo Finder" onClose={() => setMenu(false)} actions={[
        ...(canUseAlbums && matches.length ? [{
          label: `Share ${matches.length.toLocaleString()} photo${matches.length === 1 ? '' : 's'}`,
          icon: <ShareIcon size={20} color={t.ink} />,
          onPress: () => { share(matches.map(m => m.id)).catch(() => toast("Couldn't share those photos")); },
        }] : []),
        {
          label: 'Start over', icon: <RotateCcw size={20} color={t.rose} />, testID: 'start-over',
          onPress: () => {
            Alert.alert('Start over?', 'This forgets your face photos, favorites and the scan. Your camera roll is not touched.', [
              { text: 'Cancel', style: 'cancel' },
              { text: 'Start over', style: 'destructive', onPress: () => startOver() },
            ]);
          },
        },
      ]} />
    </View>
  );
}

const s = StyleSheet.create({
  brand: { flexDirection: 'row', alignItems: 'center', gap: 9, paddingBottom: 12 },
  brandText: { fontSize: 18, fontWeight: '700', letterSpacing: -0.4 },
  statusBar: { position: 'absolute', top: 0, left: 0, right: 0, opacity: 0.94 },
  rule: { borderTopWidth: StyleSheet.hairlineWidth, marginTop: 28 },
});
