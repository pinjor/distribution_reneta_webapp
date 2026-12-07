#!/usr/bin/env node
// Lifecycle smoke check: drives ONE new order through the full Renata DMS
// lifecycle via the HTTP API and reports PASS/FAIL per step.
//
// Usage:  node scripts/lifecycle-check.mjs [--base http://127.0.0.1:9081/api]
//         env: DMS_EMAIL, DMS_PASSWORD (default: seeded local admin)
//
// It creates real records (one order, one deposit) in whatever database the
// API points at. Never run it against production.

const args = process.argv.slice(2);
const argVal = (name, def) => {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : def;
};
const BASE = argVal('--base', process.env.DMS_API || 'http://127.0.0.1:9081/api');
const EMAIL = process.env.DMS_EMAIL || 'admin@swiftdistro.com';
const PASSWORD = process.env.DMS_PASSWORD || 'admin123';

if (/renata|118\.179\.223\.42|https:/.test(BASE) && !process.env.DMS_ALLOW_REMOTE) {
  console.error(`Refusing to run against ${BASE}. Set DMS_ALLOW_REMOTE=1 for a non-production remote.`);
  process.exit(2);
}

let token = '';
const results = [];

async function call(method, path, body) {
  const res = await fetch(BASE + path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data;
  try { data = JSON.parse(text); } catch { data = text; }
  return { status: res.status, data };
}

function record(step, ok, detail) {
  results.push({ step, ok, detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${step}${detail ? `  — ${detail}` : ''}`);
  return ok;
}

const errText = (r) => (typeof r.data === 'string' ? r.data.slice(0, 160) : JSON.stringify(r.data?.detail ?? r.data).slice(0, 200));
const localDate = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka' }).format(new Date());
const list = (d) => (Array.isArray(d) ? d : d?.items || d?.data || d?.results || []);

async function main() {
  const login = await call('POST', '/auth/login', { email: EMAIL, password: PASSWORD });
  if (!record('login', login.status === 200, login.status === 200 ? EMAIL : errText(login))) return;
  token = login.data.access_token;
  const me = login.data.user;
  const today = localDate();

  // Pick master data: active customer, route, PSO, vehicle, and a product with unexpired stock.
  const [customers, routes, employees, vehicles, products] = await Promise.all(
    ['/customers', '/routes', '/employees', '/vehicles', '/products'].map((p) => call('GET', p)),
  );
  const customer = list(customers.data).find((c) => c.is_active !== false);
  const route = list(routes.data)[0];
  const pso = list(employees.data).find((e) => e.id !== me.id) || list(employees.data)[0];
  const vehicle = list(vehicles.data)[0];
  let product = null;
  let batch = null;
  for (const p of list(products.data).filter((x) => x.is_active !== false)) {
    const b = await call('GET', `/stock/maintenance/product/${p.id}/batches`);
    const ok = list(b.data).find((x) => Number(x.available_quantity) >= 30 &&(!x.expiry_date || x.expiry_date > today));
    if (ok) { product = p; batch = ok; break; }
  }
  if (!record('master data available', customer && route && pso && vehicle && product,
    product ? `${customer?.name} / ${route?.name} / ${product.name} batch ${batch.batch_number} exp ${batch.expiry_date}` : 'no product with ≥30 unexpired stock')) return;

  const unitPrice = Number(product.base_price || 100);
  const qty = 10;
  const create = await call('POST', '/orders', {
    customer_id: String(customer.id), customer_name: customer.name, customer_code: customer.code,
    pso_id: String(pso.id), pso_name: `${pso.first_name} ${pso.last_name || ''}`.trim(), pso_code: pso.employee_id,
    route_code: route.route_id || route.code, route_name: route.name, delivery_date: today,
    notes: 'lifecycle-check',
    items: [{
      product_code: product.old_code || product.code || product.sku, product_name: product.name,
      quantity: qty, free_goods: 0, total_quantity: qty, trade_price: unitPrice, unit_price: unitPrice,
      batch_number: batch.batch_number, delivery_date: today, selected: true,
    }],
  });
  if (!record('1 create order', create.status === 201, create.status === 201 ? `order id ${create.data.id}` : errText(create))) return;
  const orderId = create.data.id;

  const validate = await call('POST', '/orders/validate', { order_ids: [orderId] });
  const vr = await call('GET', `/orders/${orderId}/validation-result`);
  const allocs = vr.data?.run?.batch_allocations || [];
  const expired = allocs.filter((a) => a.expiry_date && a.expiry_date < today);
  const memo = validate.data?.orders?.[0]?.memo_number;
  if (!record('2 validate', validate.status === 200 && vr.data?.run?.validation_status === 'VALIDATED',
    validate.status === 200 ? `memo ${memo}, ${allocs.length} allocation(s)` : errText(validate))) return;
  record('2b FEFO excludes expired batches', expired.length === 0,
    expired.length ? `reserved expired batch(es): ${expired.map((a) => `${a.batch_no}@${a.expiry_date}`).join(', ')}` : '');

  const print = await call('POST', '/orders/route-wise/print', { order_ids: [orderId], route_code: route.route_id || route.code });
  record('3 print memo', print.status === 200, print.status === 200 ? '' : errText(print));

  const assign = await call('POST', '/orders/route-wise/assign', {
    order_ids: [orderId], employee_id: pso.id, vehicle_id: vehicle.id, route_code: route.route_id || route.code,
  });
  if (!record('4 assign', assign.status === 200, assign.status === 200 ? `loading ${assign.data.loading_number}` : errText(assign))) return;
  const loading = assign.data.loading_number;
  const memoNow = (await call('GET', `/orders/${orderId}`)).data?.memo_number || memo;

  const approve = await call('POST', '/orders/assigned/approve-delivery', {
    loading_number: loading, memos: [{ memo_number: memoNow, delivered_quantity: qty, returned_quantity: 0 }],
  });
  if (!record('5 approve delivery (full)', approve.status === 200, approve.status === 200 ? '' : errText(approve))) return;

  const expected = qty * unitPrice;
  const collect = await call('POST', `/orders/remaining-cash/collect/${loading}`, {
    memos: [{ memo_number: memoNow, collected_amount: expected, remaining_amount: 0, deposited_amount: 0 }],
  });
  record('6 collect cash', collect.status === 200, collect.status === 200 ? `${expected}` : errText(collect));

  // A deposit accounts for all of the person's undeposited collections (this run's cash included).
  const undeposited = await call('GET', `/billing/undeposited-summary?collection_person_id=${pso.id}`);
  const toDeposit = Number(undeposited.data?.undeposited_amount || 0);
  record('6b collection recorded for deposit', undeposited.status === 200 && toDeposit >= expected,
    undeposited.status === 200 ? `undeposited ${toDeposit}` : errText(undeposited));
  const deposit = await call('POST', '/billing/deposits', {
    deposit_date: today, collection_person_id: pso.id, deposit_method: 'bKash', deposit_amount: toDeposit,
    transaction_number: `LC-${Date.now()}`, remaining_amount: 0, total_collection_amount: toDeposit, notes: 'lifecycle-check',
  });
  if (record('7 create deposit', deposit.status === 201, deposit.status === 201 ? `deposit id ${deposit.data.id}` : errText(deposit))) {
    const dApprove = await call('POST', `/billing/deposits/${deposit.data.id}/approve`, {});
    record('8 approve deposit', dApprove.status === 200, dApprove.status === 200 ? '' : errText(dApprove));
  }

  const mis = await call('GET', '/orders/mis-report');
  record('9 MIS report lists memo', mis.status === 200 && JSON.stringify(mis.data).includes(memoNow));

  const track = await call('GET', `/order-deliveries/tracking/${memoNow}`);
  const steps = track.data?.steps || [];
  const pending = steps.filter((s) => s.status !== 'completed').map((s) => s.label);
  record('10 lifecycle tracker all steps complete', track.status === 200 && steps.length > 0 && pending.length === 0,
    pending.length ? `not complete: ${pending.join(', ')}` : '');

  // ---- Phase 3: partial delivery + return check, and a postponed memo re-attempted on a new loading.
  const routeCode = route.route_id || route.code;
  const loadOne = async (label, quantity) => {
    const o = await call('POST', '/orders', {
      customer_id: String(customer.id), customer_name: customer.name, customer_code: customer.code,
      pso_id: String(pso.id), pso_name: `${pso.first_name} ${pso.last_name || ''}`.trim(), pso_code: pso.employee_id,
      route_code: routeCode, route_name: route.name, delivery_date: today, notes: `lifecycle-check ${label}`,
      items: [{
        product_code: product.old_code || product.code || product.sku, product_name: product.name,
        quantity, free_goods: 0, total_quantity: quantity, trade_price: unitPrice, unit_price: unitPrice,
        batch_number: batch.batch_number, delivery_date: today, selected: true,
      }],
    });
    if (o.status !== 201) return { error: errText(o) };
    const v = await call('POST', '/orders/validate', { order_ids: [o.data.id] });
    if (v.status !== 200) return { error: errText(v) };
    const p = await call('POST', '/orders/route-wise/print', { order_ids: [o.data.id], route_code: routeCode });
    if (p.status !== 200) return { error: errText(p) };
    const a = await call('POST', '/orders/route-wise/assign', {
      order_ids: [o.data.id], employee_id: pso.id, vehicle_id: vehicle.id, route_code: routeCode,
    });
    if (a.status !== 200) return { error: errText(a) };
    const detail = (await call('GET', `/orders/${o.data.id}`)).data || {};
    return { id: o.data.id, memo: detail.memo_number, loading: a.data.loading_number, itemId: detail.items?.[0]?.id };
  };

  const part = await loadOne('partial', 10);
  if (!record('11 second order loaded', !part.error, part.error || `memo ${part.memo}, loading ${part.loading}`)) return;
  const partial = await call('POST', '/orders/assigned/approve-delivery', {
    loading_number: part.loading,
    memos: [{ memo_number: part.memo, items: [{ order_item_id: part.itemId, delivered_quantity: 6 }] }],
  });
  record('12 approve partial delivery (6 of 10)', partial.status === 200 && partial.data?.returns_pending === 1,
    partial.status === 200 ? partial.data.message : errText(partial));
  const cash = await call('GET', '/orders/remaining-cash-list');
  const row = list(cash.data).find((r) => r.memo_number === part.memo);
  const due = Number(row?.total_amount ?? row?.pending_amount ?? NaN);
  record('12b amount due is the delivered value', due === 6 * unitPrice, `due ${due}, expected ${6 * unitPrice}`);
  const open = await call('GET', '/delivery-returns?status=REQUESTED');
  const ret = list(open.data).find((r) => r.memo_number === part.memo);
  record('13 return check listed', Boolean(ret) && Number(ret.expected_return_quantity) === 4,
    ret ? `${ret.verification_number} qty ${ret.expected_return_quantity}` : errText(open));
  if (ret) {
    const verify = await call('POST', `/delivery-returns/${ret.id}/verify`, { received_quantity: 4 });
    record('14 verify return (4 back to stock)', verify.status === 200 && verify.data?.status === 'VERIFIED',
      verify.status === 200 ? '' : errText(verify));
    const twice = await call('POST', `/delivery-returns/${ret.id}/verify`, { received_quantity: 4 });
    record('14b second verify refused', twice.status === 409, `status ${twice.status}`);
  }

  const post = await loadOne('postponed', 5);
  if (!record('15 third order loaded', !post.error, post.error || `memo ${post.memo}, loading ${post.loading}`)) return;
  const postponed = await call('POST', '/orders/assigned/approve-delivery', {
    loading_number: post.loading, memos: [{ memo_number: post.memo, delivered_quantity: 0, returned_quantity: 5 }],
  });
  record('16 approve postponed (nothing delivered)', postponed.status === 200 && postponed.data?.postponed_memos?.includes(post.memo),
    postponed.status === 200 ? postponed.data.message : errText(postponed));
  const again = await call('POST', '/orders/route-wise/assign', {
    order_ids: [post.id], employee_id: pso.id, vehicle_id: vehicle.id, route_code: routeCode,
  });
  if (record('17 re-assign postponed memo to a new loading', again.status === 200 && again.data.loading_number !== post.loading,
    again.status === 200 ? `loading ${again.data.loading_number}` : errText(again))) {
    const full = await call('POST', '/orders/assigned/approve-delivery', {
      loading_number: again.data.loading_number, memos: [{ memo_number: post.memo, delivered_quantity: 5, returned_quantity: 0 }],
    });
    record('18 deliver re-attempt in full', full.status === 200, full.status === 200 ? '' : errText(full));
  }

  const consistency = await call('GET', '/stock/maintenance/consistency-check');
  record('19 stock consistency check', consistency.status === 200 && consistency.data?.ok === true,
    consistency.status === 200 ? `${consistency.data.checked_batches} batches, ${consistency.data.issue_count} issue(s)` : errText(consistency));
}

main()
  .catch((e) => record('unexpected error', false, e.message))
  .finally(() => {
    const failed = results.filter((r) => !r.ok).length;
    console.log(`\n${results.length - failed}/${results.length} checks passed`);
    process.exit(failed ? 1 : 0);
  });
