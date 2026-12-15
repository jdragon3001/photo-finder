// Getting found photos out: an album on iPhone, the share sheet everywhere.
import { Platform } from 'react-native';
import { Album, Asset } from 'expo-media-library';
import FaceScanner from '../../modules/face-scanner';

export const ALBUM = 'Photo Finder';
export const FAVORITES_ALBUM = 'Photo Finder Favorites';

/** iPhone albums only point at photos, so this never makes copies. Adding again only adds what's new. */
export async function addToAlbum(name: string, ids: string[]): Promise<void> {
  const assets = ids.map(id => new Asset(id));
  const album = await Album.get(name);
  if (album) await album.add(assets);
  else await Album.create(name, assets);
}

/** Albums are a copy on Android, so there it is the share sheet instead. */
export const canUseAlbums = Platform.OS === 'ios';

export async function share(ids: string[]): Promise<boolean> {
  if (!ids.length) return false;
  // iOS shares files; Android shares the photo library's own content:// links.
  const uris = Platform.OS === 'ios' ? await Promise.all(ids.map(id => new Asset(id).getUri())) : ids;
  return FaceScanner.share(uris);
}
