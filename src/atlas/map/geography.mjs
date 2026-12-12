// Only load the generalized Natural Earth borders for offline or state selection.
let geography;
export function getGeography() {
  return geography ??= fetch(new URL('./borders.json', import.meta.url)).then(response => {
    if (!response.ok) throw Error('Local geographic outlines are unavailable.');
    return response.json();
  });
}
