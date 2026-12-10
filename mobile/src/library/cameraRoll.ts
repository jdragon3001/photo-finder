// The phone's photo library: which photos exist, and asking to see them.
import { AssetField, MediaType, Query, getPermissionsAsync, requestPermissionsAsync, presentPermissionsPicker, type PermissionResponse } from 'expo-media-library';

export type LibraryPhoto = { id: string; modified: number; created: number; filename: string | null; width: number; height: number };
export type Access = 'all' | 'limited' | 'none' | 'undetermined';

const accessOf = (p: PermissionResponse): Access =>
  p.status === 'undetermined' ? 'undetermined' : p.granted ? (p.accessPrivileges === 'limited' ? 'limited' : 'all') : 'none';

export const checkAccess = async () => accessOf(await getPermissionsAsync(false, ['photo']));
export const askAccess = async () => accessOf(await requestPermissionsAsync(false, ['photo']));
/** iOS limited access: let people pick more photos. */
export const pickMorePhotos = () => presentPermissionsPicker(['photo']);

/** Every photo on the phone, newest first. Cheap: reads only the library's index, not the photos. */
export async function listPhotos(): Promise<LibraryPhoto[]> {
  const rows = await new Query()
    .eq(AssetField.MEDIA_TYPE, MediaType.IMAGE)
    .orderBy({ key: AssetField.CREATION_TIME, ascending: false })
    .exeForMetadata();
  return rows.map(r => ({ id: r.id, modified: r.modificationTime ?? 0, created: r.creationTime ?? 0, filename: r.filename, width: r.width ?? 0, height: r.height ?? 0 }));
}
