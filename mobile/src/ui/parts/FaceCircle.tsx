import { StyleSheet, View } from 'react-native';
import { Image } from 'expo-image';

/** A round crop of one face, cut from the whole photo by its box (fractions of width and height). */
export function FaceCircle({ uri, box, aspect, size, border }: { uri: string; box: number[]; aspect: number; size: number; border: string }) {
  const [x0, y0, x1, y1] = box;
  const a = aspect > 0 ? aspect : 1;
  // Work in units where the photo is 1 wide and 1/a tall; the face should fill about 60% of the circle.
  const faceW = x1 - x0, faceH = (y1 - y0) / a;
  const scale = size / (1.65 * Math.max(faceW, faceH, 0.01));
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2 / a;
  return (
    <View style={[s.clip, { width: size, height: size, borderRadius: size / 2, borderColor: border }]}>
      <Image
        source={{ uri }}
        recyclingKey={uri}
        style={{ position: 'absolute', width: scale, height: scale / a, left: size / 2 - cx * scale, top: size / 2 - cy * scale }}
        contentFit="fill"
        transition={180}
      />
    </View>
  );
}

const s = StyleSheet.create({ clip: { overflow: 'hidden', borderWidth: 1 } });
