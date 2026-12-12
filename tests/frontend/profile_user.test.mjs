// Testes da resolução do usuário/banner no overlay de perfil (BipProfileUser).
// Executar com:
//   node --test tests/frontend/profile_user.test.mjs

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', '..', 'veja.html'), 'utf8');

const START = '// ==== BIP_PROFILE_USER_START ====';
const END = '// ==== BIP_PROFILE_USER_END ====';
const start = html.indexOf(START);
const end = html.indexOf(END);
assert.ok(start >= 0 && end > start, 'bloco BIP_PROFILE_USER não encontrado em veja.html');

const context = vm.createContext({ window: {} });
vm.runInContext(html.slice(start, end), context, { filename: 'veja.html#BipProfileUser' });
const { isOwnProfile, isVideoUrl, resolve, banner } = context.window.BipProfileUser;

test('1. isOwnProfile normaliza número e string', () => {
  assert.equal(isOwnProfile(8, 8), true);
  assert.equal(isOwnProfile('8', 8), true);
  assert.equal(isOwnProfile(8, '8'), true);
  assert.equal(isOwnProfile(9, 8), false);
  assert.equal(isOwnProfile(null, 8), false);
});

test('2. próprio perfil usa session.user e preserva campos extras', () => {
  const resolved = resolve({
    isOwn: true,
    sessionUser: {
      id: 8,
      displayName: 'Ana',
      avatarUrl: '/uploads/avatars/ana.png',
      bannerUrl: '/uploads/banners/ana.mp4',
      bannerIsVideo: true,
    },
    profileData: { id: 8, friendshipId: 42, bio: 'bio do overlay' },
    lookupUser: { id: 8, displayName: 'antigo' },
  });

  assert.equal(resolved.bannerUrl, '/uploads/banners/ana.mp4');
  assert.equal(resolved.avatarUrl, '/uploads/avatars/ana.png');
  assert.equal(resolved.displayName, 'Ana');
  assert.equal(resolved.friendshipId, 42, 'campos ausentes na sessão são preservados');
  assert.equal(resolved.bio, 'bio do overlay');
});

test('3. outros perfis usam profileData, depois lookup, depois fallback', () => {
  const profileData = { id: 9, bannerUrl: '/uploads/banners/b.png' };
  assert.equal(
    resolve({ isOwn: false, profileData, lookupUser: { id: 9, bannerUrl: null } }),
    profileData
  );

  const lookup = { id: 10, displayName: 'Lookup' };
  assert.equal(resolve({ isOwn: false, lookupUser: lookup }), lookup);

  const fallback = { id: 11, displayName: 'Desconhecido' };
  assert.equal(resolve({ isOwn: false, fallback }), fallback);
});

test('4. próprio perfil sem sessão cai no comportamento anterior', () => {
  const profileData = { id: 8, bannerUrl: '/uploads/banners/x.png' };
  assert.equal(resolve({ isOwn: true, sessionUser: null, profileData }), profileData);
});

test('5. banner normaliza URL e tipo', () => {
  const empty = banner({});
  assert.equal(empty.url, null);
  assert.equal(empty.isVideo, false);

  const video = banner({ bannerUrl: '/uploads/banners/x.mp4' });
  assert.equal(video.url, '/uploads/banners/x.mp4');
  assert.equal(video.isVideo, true);

  const webm = banner({ bannerUrl: '/uploads/banners/x.webm' });
  assert.equal(webm.isVideo, true);

  const image = banner({ bannerUrl: '/uploads/banners/x.png' });
  assert.equal(image.url, '/uploads/banners/x.png');
  assert.equal(image.isVideo, false);

  // bannerIsVideo explícito prevalece.
  assert.equal(banner({ bannerUrl: '/x.png', bannerIsVideo: true }).isVideo, true);
  assert.equal(banner({ bannerUrl: '/x.mp4', bannerIsVideo: false }).isVideo, false);
});

test('6. isVideoUrl ignora query string e é case-insensitive', () => {
  assert.equal(isVideoUrl('/uploads/banners/x.MP4?expires=1'), true);
  assert.equal(isVideoUrl('/uploads/banners/x.webm#t=1'), true);
  assert.equal(isVideoUrl('/uploads/banners/x.png'), false);
  assert.equal(isVideoUrl(null), false);
});
