// Section 1: the photos of you that the app looks for.
import { useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, { FadeIn, LinearTransition, ZoomIn, ZoomOut } from 'react-native-reanimated';
import * as ImagePicker from 'expo-image-picker';
import { done } from '../haptics';
import { Camera, Images, Plus, X } from 'lucide-react-native';
import { addRefsFromFiles, removeRef, toast, useFinder } from '../../finder/store';
import { FaceCircle } from './FaceCircle';
import { Sheet } from './Sheet';
import { type as tp, useTheme } from '../theme';

const SIZE = 68;

export function YourFace() {
  const t = useTheme();
  const refs = useFinder(s => s.refs);
  const [sheet, setSheet] = useState(false);
  const [busy, setBusy] = useState(0);

  async function add(files: ImagePicker.ImagePickerAsset[]) {
    setBusy(files.length);
    const added = await addRefsFromFiles(files.map(f => ({ uri: f.uri })));
    setBusy(0);
    const missed = files.length - added;
    if (added) done();
    if (missed) toast(missed === 1 && files.length === 1 ? 'No face found in that photo' : `No face found in ${missed} of those photos`);
  }

  async function choose() {
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsMultipleSelection: true, selectionLimit: 10, quality: 1 });
    if (!r.canceled) await add(r.assets);
  }

  async function selfie() {
    const p = await ImagePicker.requestCameraPermissionsAsync();
    if (!p.granted) return toast('Camera access is off. Turn it on in Settings.');
    const r = await ImagePicker.launchCameraAsync({ cameraType: ImagePicker.CameraType.front, quality: 1 });
    if (!r.canceled) await add(r.assets);
  }

  function confirmRemove(id: string) {
    Alert.alert('Remove this photo of you?', 'Matches are worked out again without it.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Remove', style: 'destructive', onPress: () => removeRef(id) },
    ]);
  }

  return (
    <View>
      <Text style={[tp.label, { color: t.mute }]}>1 · Photos of you</Text>
      <Animated.View layout={LinearTransition.springify().damping(20)} style={s.row}>
        {refs.map(r => (
          <Animated.View key={r.id} entering={ZoomIn.springify().damping(14)} exiting={ZoomOut.duration(160)}
            layout={LinearTransition.springify().damping(20)}>
            <Pressable onLongPress={() => confirmRemove(r.id)} accessibilityLabel="Photo of you" accessibilityHint="Long-press to remove">
              <FaceCircle uri={r.uri} box={r.box} aspect={r.aspect} size={SIZE} border={t.line} />
            </Pressable>
            <Pressable testID="remove-ref" onPress={() => confirmRemove(r.id)} hitSlop={8} accessibilityLabel="Remove this photo of you"
              style={[s.remove, { backgroundColor: t.card, borderColor: t.line }]}>
              <X size={12} color={t.mute} strokeWidth={2.5} />
            </Pressable>
          </Animated.View>
        ))}
        {busy > 0 && (
          <Animated.View entering={FadeIn} style={[s.add, { borderColor: t.line }]}>
            <ActivityIndicator color={t.mute} />
          </Animated.View>
        )}
        <Animated.View layout={LinearTransition.springify().damping(20)}>
          <Pressable testID="add-face" onPress={() => setSheet(true)} accessibilityRole="button" accessibilityLabel="Add photos of you"
            style={({ pressed }) => [s.add, { borderColor: pressed ? t.ink : t.line }]}>
            <Plus size={26} color={t.mute} strokeWidth={1.8} />
          </Pressable>
        </Animated.View>
      </Animated.View>
      <Text style={[tp.small, { color: t.mute, marginTop: 10 }]}>
        {refs.length < 5
          ? 'Add 5 to 10 photos of your face. Different angles and light help most.'
          : 'Long-press a face to remove it. Tap “That’s me” on any found photo to add it here.'}
      </Text>
      <Sheet open={sheet} onClose={() => setSheet(false)} title="Add photos of you" actions={[
        { label: 'Choose photos', testID: 'choose-photos', icon: <Images size={22} color={t.ink} />, onPress: choose },
        { label: 'Take a selfie', testID: 'take-selfie', icon: <Camera size={22} color={t.ink} />, onPress: selfie },
      ]} />
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginTop: 12 },
  add: { width: SIZE, height: SIZE, borderRadius: SIZE / 2, borderWidth: 1.5, borderStyle: 'dashed', alignItems: 'center', justifyContent: 'center' },
  remove: { position: 'absolute', top: -3, right: -3, width: 22, height: 22, borderRadius: 11, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
});
