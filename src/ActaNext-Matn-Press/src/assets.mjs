import { assert, sha } from './inputs.mjs';
export const fonts = {
  R: {
    name: 'IBMPlexSansArabic-Regular',
    bbox: [-203, -568, 7555, 1075],
    ascent: 1085,
    descent: -415,
    cap: 698,
    stem: 76,
    hash: '6f611412270a132bbac838da9259d4c68569b4175f3b3b8fa3fa36a30b56dab9',
  },
  B: {
    name: 'IBMPlexSansArabic-SemiBold',
    bbox: [-233, -588, 7925, 1107],
    ascent: 1085,
    descent: -415,
    cap: 698,
    stem: 116,
    hash: '597bd5502e5997be4414e4c9c88834b30ff3784250c84f20bce2b20e53ebd467',
  },
  A: {
    name: 'Amiri-Regular',
    bbox: [-438, -900, 11467, 1815],
    ascent: 1124,
    descent: -634,
    cap: 646,
    stem: 75,
    hash: 'ab391c4147d054c48976e98322ad0eefe1427aa0e0502a12a4c75d80a70cfcd7',
  },
  D: {
    name: 'Amiri-Bold',
    bbox: [-447, -909, 11550, 1823],
    ascent: 1124,
    descent: -634,
    cap: 646,
    stem: 124,
    hash: 'cfccb794268e7d573d857e6d6a67f89cf8a053e8ffd85dfa0c8ec1bb36fc4827',
  },
};
export function loadAssets(get) {
  const set = {};
  for (const [id, info] of Object.entries(fonts)) {
    const ttf = get('assets/fonts/' + info.name + '.ttf');
    assert(sha(ttf) === info.hash, 'FONT');
    set[id] = { ...info, ttf };
  }
  const icc = get('assets/srgb.icc');
  assert(sha(icc) === 'db3cda092530416834266e0798ec9e21d814e33d5436c1f9afdd9c6211373130', 'ICC');
  return { fonts: set, icc };
}
