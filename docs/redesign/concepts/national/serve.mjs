// Run with node docs/redesign/concepts/national/serve.mjs from the repo.
import { createServer, loadEnv } from 'vite';
import { fileURLToPath } from 'node:url';
const root = fileURLToPath(new URL('../../',import.meta.url));
const repo = fileURLToPath(new URL('../../../../',import.meta.url));
const {VITE_GOOGLE_MAPS_API_KEY: key} = loadEnv('development',repo,'VITE_GOOGLE_MAPS_API_KEY');
const server = await createServer({
  configFile:false,root,envFile:false,publicDir:false,
  cacheDir:fileURLToPath(new URL('../../../../tmp/national-vite/',import.meta.url)),
  define:{'import.meta.env.VITE_GOOGLE_MAPS_API_KEY':JSON.stringify(key||'')},
  server:{port:5188,strictPort:true,host:'127.0.0.1',fs:{allow:[root]},watch:{ignored:['**/previews/**','**/source/**']}}
});
await server.listen();
console.log('National preview at http://127.0.0.1:5188/concepts/national/');
