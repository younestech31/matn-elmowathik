// Standalone pages do not connect on their own. Accept a single, fresh port
// from our direct embedding context. The ordinary window message never carries
// a source file, and this receiver never forwards a file or an authority token.
const protocol = 'MatnDesk/1';
let port = null,
  handler = null;
function wake() {
  if (port && handler) port.postMessage({ stage: 'ready' });
}
function attach(event) {
  if (
    parent === window ||
    event.source !== parent ||
    port ||
    event.data !== protocol ||
    event.ports.length !== 1
  )
    return;
  window.removeEventListener('message', attach);
  port = event.ports[0];
  port.onmessage = async ({ data }) => {
    if (!handler || data?.kind !== 'show' || !Number.isSafeInteger(data.request)) return;
    const request = data.request;
    try {
      await handler(data.content);
      port.postMessage({ stage: 'shown', request });
    } catch (e) {
      port.postMessage({ stage: 'blocked', request, reason: e?.press === 'NO_WASM' ? 'wasm' : 'mismatch' });
    }
  };
  wake();
}
if (parent !== window) window.addEventListener('message', attach);
export function acceptSelection(callback) {
  handler = callback;
  wake();
}
export function state(count, blocked, same) {
  // Only a small state tuple ever returns to the host. No identifiers, file
  // names, hashes, search strings, vault contents, typed text or passphrases.
  port?.postMessage({ stage: 'state', count, blocked: !!blocked, same: !!same });
}
