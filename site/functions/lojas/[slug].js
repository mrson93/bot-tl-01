import {collectionPage} from '../_collection.js';
import {responseHead} from '../_site.js';

export function onRequestGet({params,env,request}) {
  return collectionPage(env,'shop',String(params.slug||''),new URL(request?.url||'https://x/').searchParams.get('pagina'));
}

export async function onRequestHead(context) {
  return responseHead(await onRequestGet(context));
}
