import { NativeModule, requireNativeModule } from 'expo';

export type NativeAnalysis = {
  /** x0, y0, x1, y1 per face, as fractions of the photo's width and height */
  boxes: number[];
  scores: number[];
  /** 512 little-endian float32 values per face: the face fingerprints */
  embeddings: Uint8Array;
  /** The photo's upright size in pixels as it was read */
  width: number;
  height: number;
};

declare class FaceScannerModule extends NativeModule<{ onBackgroundStop: () => void }> {
  load(): Promise<{ accelerator: string }>;
  analyze(uri: string, reference: boolean): Promise<NativeAnalysis>;
  /** Opens the share sheet. iOS takes file:// URLs, Android content:// URIs. */
  share(uris: string[]): Promise<boolean>;
  /** Keeps scanning after the app is left. False when the phone won't. */
  beginBackground(total: number, title: string, subtitle: string): Promise<boolean>;
  updateBackground(done: number, total: number, subtitle: string): Promise<void>;
  endBackground(finished: boolean): Promise<void>;
}

export default requireNativeModule<FaceScannerModule>('FaceScanner');
