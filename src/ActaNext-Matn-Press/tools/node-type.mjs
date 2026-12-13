import * as hb from 'harfbuzzjs';
import { assets } from './env.mjs';
import { typesetter } from '../src/typeset.mjs';
export const nodeType = () => typesetter(assets(), hb);
