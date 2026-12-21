export async function loadAccount(fetch, id) {
  const response = await fetch(`/accounts/${encodeURIComponent(id)}`);
  if (!response.ok) throw new Error('Account lookup failed');
  return response.json();
}
