// The two immutable shells, with no user data. Keep megabytes of markup out
// of the minifier. The standalone build has one inert application/json node.
export const frames =
  import.meta.env.MODE === 'portable'
    ? JSON.parse(document.getElementById('desk-tools-embedded').textContent)
    : {
        press: { src: '/desk-tools/press.html', credentialless: '' },
        check: { src: '/desk-tools/check.html', credentialless: '' },
      };
