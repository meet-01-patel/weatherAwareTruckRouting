/**
 * Whether the browser can create a WebGL2 context, which MapLibre 5+ needs.
 *
 * Browsers can withhold WebGL entirely: Chrome, for one, turns graphics off for
 * the rest of a session after its GPU process crashes, and recent versions no
 * longer fall back to software rendering.
 */
export function supportsWebGL2(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl2')
    gl?.getExtension('WEBGL_lose_context')?.loseContext() // free the probe context right away
    return gl !== null
  } catch {
    return false
  }
}
