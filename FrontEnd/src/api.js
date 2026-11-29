export async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(Array.isArray(detail)
      ? detail.map((error) => error.msg).join('; ')
      : typeof detail === 'string' ? detail : `Request failed (${response.status}). Please try again.`)
  }
  return response.status === 204 ? null : response.json()
}
