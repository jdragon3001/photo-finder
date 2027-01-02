// How the verify tool runs this checkout: the web folder served as it is on photofinder.dev (a static site, no build).
const at = `http://127.0.0.1:${process.env.PORT}`;
export const start = `node -e "import('./eval/serve.mjs').then(m => m.startServer(+process.env.PORT))"`;
export const address = at;
import { models } from './walks/lib.mjs';
// The building finder's models come from this Mac's copy from the first load on (walks/lib.mjs), not a 1.4 GB download from Hugging Face
export const states = {
  landing: { title: 'Building Style Finder landing page', go: () => '/buildings/' },
  buildings: { title: 'Building Style Finder', go: async (world, page) => { await models(page); return '/buildings/app.html'; } },
  faces: { title: 'Photo Finder (faces)', go: () => '/' },
};
