// The look of photofinder.dev: warm stone greys, one orange accent, green for "that's you".
import { useColorScheme } from 'react-native';

const light = {
  bg: '#fafaf9', card: '#ffffff', ink: '#1c1917', mute: '#78716c', line: '#e7e5e4',
  accent: '#1c1917', onAccent: '#fafaf9', orange: '#ea580c', good: '#15803d', rose: '#f43f5e',
  gold: '#f59e0b', scrim: 'rgba(0,0,0,0.55)', shadow: 'rgba(28,25,23,0.18)',
};
const dark: typeof light = {
  bg: '#0c0a09', card: '#1c1917', ink: '#fafaf9', mute: '#a8a29e', line: '#292524',
  accent: '#fafaf9', onAccent: '#0c0a09', orange: '#fb923c', good: '#4ade80', rose: '#fb7185',
  gold: '#f59e0b', scrim: 'rgba(0,0,0,0.6)', shadow: 'rgba(0,0,0,0.5)',
};

export type Theme = typeof light;
export const useTheme = (): Theme => (useColorScheme() === 'dark' ? dark : light);

export const radius = { sm: 8, md: 12, lg: 20, pill: 999 };
export const type = {
  hero: { fontSize: 44, lineHeight: 46, fontWeight: '700' as const, letterSpacing: -1.8 },
  title: { fontSize: 22, fontWeight: '600' as const, letterSpacing: -0.4 },
  big: { fontSize: 28, lineHeight: 32, fontWeight: '700' as const, letterSpacing: -0.8 },
  body: { fontSize: 15, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 18 },
  label: { fontSize: 12, fontWeight: '600' as const, letterSpacing: 0.7, textTransform: 'uppercase' as const },
};
