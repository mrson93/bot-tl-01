import {responseHead} from './_site.js';
import {paginaRaioX} from './_raio_x.js';
export function onRequestGet({env}){return paginaRaioX(env);}
export async function onRequestHead(context){return responseHead(await onRequestGet(context));}
