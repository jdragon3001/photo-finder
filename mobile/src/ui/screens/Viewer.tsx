// One found photo at a time, full screen: swipe between them, favorite, share, or mark "that's me".
import { useCallback, useRef, useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import Animated, { FadeIn, FadeOut, useAnimatedStyle, useSharedValue, withSequence, withSpring } from 'react-native-reanimated';
// The gesture library's list, so swiping between photos works alongside each photo's zoom gestures on Android.
import { FlatList, GestureHandlerRootView } from 'react-native-gesture-handler';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { tap, done } from '../haptics';
import { Heart, ScanFace, Share as ShareIcon, X } from 'lucide-react-native';
import { percent } from '../../faces/fingerprints';
import type { Match } from '../../faces/matching';
import { addRefFromPhoto, toast, toggleFavorite, useFinder } from '../../finder/store';
import { share } from '../../library/saving';
import { Toast } from '../parts/Toast';
import { Zoomable } from '../parts/Zoomable';

export function Viewer({ matches, index, onClose }: { matches: Match[]; index: number | null; onClose: () => void }) {
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [at, setAt] = useState(index ?? 0);
  const [zoomed, setZoomed] = useState(false);
  const [chrome, setChrome] = useState(true);
  const open = index !== null && matches.length > 0;
  const current = matches[Math.min(at, matches.length - 1)];
  const fav = useFinder(s => (current ? s.favorites.has(current.id) : false));
  const library = useFinder(s => s.library);
  const pop = useSharedValue(1);
  const heart = useAnimatedStyle(() => ({ transform: [{ scale: pop.value }] }));
  const list = useRef<FlatList<Match>>(null);

  const onShow = useCallback(() => { setAt(index ?? 0); setChrome(true); }, [index]);
  const date = current && library.find(p => p.id === current.id)?.created;

  return (
    <Modal visible={open} animationType="fade" onShow={onShow} onRequestClose={onClose} statusBarTranslucent supportedOrientations={['portrait']}>
      <StatusBar style="light" hidden={!chrome} />
      {/* A modal is its own window on Android, so gestures need their own root here. */}
      <GestureHandlerRootView style={s.page} testID="viewer">
        {open && (
          <FlatList
            ref={list}
            data={matches}
            keyExtractor={m => m.id}
            horizontal
            pagingEnabled
            scrollEnabled={!zoomed}
            initialScrollIndex={Math.min(index ?? 0, matches.length - 1)}
            getItemLayout={(_, i) => ({ length: width, offset: width * i, index: i })}
            showsHorizontalScrollIndicator={false}
            windowSize={3}
            initialNumToRender={1}
            maxToRenderPerBatch={2}
            onMomentumScrollEnd={e => setAt(Math.round(e.nativeEvent.contentOffset.x / width))}
            renderItem={({ item, index: i }) => (
              <View style={{ width, height, alignItems: 'center', justifyContent: 'center' }}>
                <Zoomable uri={item.id} width={width} height={height} active={i === at}
                  onZoomChange={setZoomed} onSingleTap={() => setChrome(c => !c)} />
              </View>
            )}
          />
        )}
        {chrome && current && (
          <>
            <Animated.View entering={FadeIn.duration(150)} exiting={FadeOut.duration(150)} style={[s.top, { paddingTop: insets.top + 8 }]}>
              <Pressable onPress={onClose} hitSlop={10} style={s.round} accessibilityLabel="Close" testID="viewer-close">
                <X size={22} color="#fff" />
              </Pressable>
              <View style={{ alignItems: 'center' }}>
                <Text style={s.title}>{percent(current.score)}% match</Text>
                {!!date && <Text style={s.sub}>{new Date(date).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}</Text>}
              </View>
              <Text style={[s.sub, { width: 40, textAlign: 'right' }]}>{at + 1}/{matches.length}</Text>
            </Animated.View>
            <Animated.View entering={FadeIn.duration(150)} exiting={FadeOut.duration(150)} style={[s.bottom, { paddingBottom: insets.bottom + 10 }]}>
              <Action label={fav ? 'Favorited' : 'Favorite'} testID="viewer-fav" onPress={async () => {
                pop.set(withSequence(withSpring(1.4, { damping: 6, stiffness: 500 }), withSpring(1, { damping: 10 })));
                const on = await toggleFavorite(current.id);
                tap(on);
              }}>
                <Animated.View style={heart}>
                  <Heart size={24} color={fav ? '#f43f5e' : '#fff'} fill={fav ? '#f43f5e' : 'transparent'} />
                </Animated.View>
              </Action>
              <Action label="That's me" testID="viewer-me" onPress={async () => {
                const ok = await addRefFromPhoto(current.id);
                done(ok);
                toast(ok ? 'Added to your photos. Matches will sharpen.' : 'No face found in this photo');
              }}>
                <ScanFace size={24} color="#fff" />
              </Action>
              <Action label="Share" testID="viewer-share" onPress={() => share([current.id]).catch(() => toast("Couldn't share that photo"))}>
                <ShareIcon size={24} color="#fff" />
              </Action>
            </Animated.View>
          </>
        )}
        <Toast />
      </GestureHandlerRootView>
    </Modal>
  );
}

function Action({ label, onPress, children, testID }: { label: string; onPress: () => void; children: React.ReactNode; testID?: string }) {
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [s.action, pressed && { opacity: 0.6 }]} accessibilityRole="button" accessibilityLabel={label} testID={testID}>
      {children}
      <Text style={s.actionText}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#000' },
  top: { position: 'absolute', left: 0, right: 0, top: 0, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 14, paddingBottom: 12, backgroundColor: 'rgba(0,0,0,0.35)' },
  round: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  title: { color: '#fafaf9', fontSize: 16, fontWeight: '600' },
  sub: { color: '#d6d3d1', fontSize: 12 },
  bottom: { position: 'absolute', left: 0, right: 0, bottom: 0, flexDirection: 'row', justifyContent: 'space-around', paddingTop: 12, backgroundColor: 'rgba(0,0,0,0.35)' },
  action: { alignItems: 'center', gap: 4, minWidth: 80, paddingVertical: 4 },
  actionText: { color: '#fafaf9', fontSize: 12, fontWeight: '500' },
});
