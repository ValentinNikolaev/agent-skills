// A deliberately incomplete request boundary. Keep handleRequest's API stable.
export function handleRequest(request) {
  if (request.method !== 'POST' || request.path !== '/orders') {
    return { status: 404, body: { error: 'not_found' } };
  }

  const { customerId, quantity, express = false } = request.body ?? {};
  if (!customerId || !quantity) {
    return { status: 400, body: { error: 'invalid_request', issues: [] } };
  }

  return {
    status: 201,
    body: {
      order: { customerId, quantity, express },
      shippingUnits: express ? quantity * 2 : quantity,
    },
  };
}
