import Svg, { Circle, G, Path, Rect } from 'react-native-svg';

/** The Photo Finder mark: a face inside scan corners. */
export function Logo({ size = 28, color = '#ea580c' }: { size?: number; color?: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 64 64">
      <Rect width={64} height={64} rx={15} fill={color} />
      <G fill="none" stroke="#fff" strokeWidth={5} strokeLinecap="round" strokeLinejoin="round">
        <Path d="M14 22v-4a4 4 0 0 1 4-4h4M42 14h4a4 4 0 0 1 4 4v4M50 42v4a4 4 0 0 1-4 4h-4M22 50h-4a4 4 0 0 1-4-4v-4" />
        <Path d="M24 37s3 4 8 4 8-4 8-4" />
      </G>
      <Circle cx={25} cy={27} r={3} fill="#fff" />
      <Circle cx={39} cy={27} r={3} fill="#fff" />
    </Svg>
  );
}
