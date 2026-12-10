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

declare class FaceScannerModule extends NativeModule<{}> {
  load(): Promise<{ accelerator: string }>;
  analyze(uri: string, reference: boolean): Promise<NativeAnalysis>;
  /** Opens the share sheet. iOS takes file:// URLs, Android content:// URIs. */
  share(uris: string[]): Promise<boolean>;
}

export default requireNativeModule<FaceScannerModule>('FaceScanner');
