#!/usr/bin/env node
// Lifecycle smoke check: drives ONE new order through the full Renata DMS
// lifecycle via the HTTP API and reports PASS/FAIL per step.
//
// Usage:  node scripts/lifecycle-check.mjs [--base http://127.0.0.1:9081/api]
//         env: DMS_EMAIL, DMS_PASSWORD (default: seeded local admin); DMS_DA_PHONE, DMS_DA_PASSWORD (existing delivery person)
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
// Validate; an order held for approval (credit limit / overdue dues, BR-CREDIT) is approved with a reason,
// as a depot manager does on Delivery Order -> "Approve exception".
let exceptionsApproved = 0;
async function validateOrder(orderId) {
  const v = await call('POST', '/orders/validate', { order_ids: [orderId] });
  if (v.status !== 200) return v;
  if (v.data?.orders?.[0]?.validation_status === 'PENDING_APPROVAL') {
    const ok = await call('POST', `/orders/${orderId}/approve-exception`, { reason: 'lifecycle-check: approved by manager' });
    if (ok.status !== 200) return ok;
    exceptionsApproved += 1;
    const again = await call('GET', `/orders/${orderId}`);
    return { status: 200, data: { orders: [again.data] } };
  }
  return v;
}

const list = (d) => (Array.isArray(d) ? d : d?.items || d?.data || d?.results || []);

async function main() {
  const login = await call('POST', '/auth/login', { email: EMAIL, password: PASSWORD });
  if (!record('login', login.status === 200, login.status === 200 ? EMAIL : errText(login))) return;
  token = login.data.access_token;
  const me = login.data.user;
  // Money issues already in the database (e.g. seeded demo data); step 42 fails only on new ones.
  const issueKey = (i) => `${i.type}:${i.order_id ?? ''}:${i.deposit_id ?? ''}`;
  const moneyBefore = await call('GET', '/billing/consistency-check');
  const knownIssues = new Set((moneyBefore.data?.issues || []).map(issueKey));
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

  const validate = await validateOrder(orderId);
  const vr = await call('GET', `/orders/${orderId}/validation-result`);
  const allocs = vr.data?.run?.batch_allocations || [];
  const expired = allocs.filter((a) => a.expiry_date && a.expiry_date < today);
  const memo = validate.data?.orders?.[0]?.memo_number;
  if (!record('2 validate', validate.status === 200 && vr.data?.run?.validation_status === 'VALIDATED',
    validate.status === 200
      ? `memo ${memo}, ${allocs.length} allocation(s)${vr.data?.run?.validation_status === 'VALIDATED' ? ''
        : ` — ${vr.data?.run?.validation_status}: ${(vr.data?.messages || []).filter((m) => m.blocking).map((m) => m.message).join('; ')}`}`
      : errText(validate))) return;
  if (exceptionsApproved) record('2a credit/overdue exception approved with a reason', true, 'BR-CREDIT held the order');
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
  const loadOne = async (label, quantity, assignee = pso) => {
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
    const v = await validateOrder(o.data.id);
    if (v.status !== 200) return { error: errText(v) };
    const p = await call('POST', '/orders/route-wise/print', { order_ids: [o.data.id], route_code: routeCode });
    if (p.status !== 200) return { error: errText(p) };
    const a = await call('POST', '/orders/route-wise/assign', {
      order_ids: [o.data.id], employee_id: assignee.id, vehicle_id: vehicle.id, route_code: routeCode,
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

  // ---- Phase 5: the delivery app. A delivery-role user accepts, checks in, reports a partial
  // delivery on credit, the depot approves from that report, then the app collects and deposits.
  // An existing delivery person can be used instead (e.g. on staging): DMS_DA_PHONE, DMS_DA_PASSWORD.
  const DA_PHONE = process.env.DMS_DA_PHONE || '01700000099';
  const DA_PASSWORD = process.env.DMS_DA_PASSWORD || 'delivery-check-1';
  const staff = list((await call('GET', '/employees')).data);
  let da = staff.find((e) => (e.phone || '').endsWith(DA_PHONE.slice(1)));
  if (!da) {
    const made = await call('POST', '/employees/', {
      employee_id: 'EMP-0000', first_name: 'Lifecycle', last_name: 'Delivery', phone: DA_PHONE,
      role: 'delivery', depot_id: me.depot_id || null, password: DA_PASSWORD, is_active: true,
    });
    if (!record('20 delivery user created', made.status === 200 || made.status === 201, made.status < 300 ? '' : errText(made))) return;
    da = made.data;
  }
  const mob = await loadOne('mobile', 10, da);
  if (!record('20 memo assigned to delivery user', !mob.error, mob.error || `memo ${mob.memo}, loading ${mob.loading}`)) return;
  const adminToken = token;
  const daLogin = await call('POST', '/auth/login', { phone: DA_PHONE, password: DA_PASSWORD });
  if (!record('21 delivery login by phone', daLogin.status === 200 && daLogin.data.user?.role === 'delivery', daLogin.status === 200 ? DA_PHONE : errText(daLogin))) return;
  token = daLogin.data.access_token;
  const mine = await call('GET', '/mobile/me/memos');
  const m = list(mine.data).find((x) => x.id === mob.id);
  record('22 my memos list it with items and total', Boolean(m) && m.items?.length === 1 && Number(m.total_amount) === 10 * unitPrice,
    m ? `${m.memo_number} ${m.total_amount}, status ${m.delivery_status}` : errText(mine));
  const notMine = await call('GET', `/mobile/me/memos/${orderId}`);
  record('22b another person\'s memo is hidden', notMine.status === 404, `status ${notMine.status}`);
  const acc = await call('POST', '/mobile/me/memos/accept', { order_ids: [mob.id] });
  record('23 accept', acc.status === 200 && acc.data.accepted?.includes(mob.id), acc.status === 200 ? '' : errText(acc));
  const chk = await call('POST', `/mobile/me/memos/${mob.id}/check-in`, { latitude: 23.78, longitude: 90.4 });
  record('24 check in', chk.status === 200 && chk.data.delivery_status === 'DELIVERY_IN_PROGRESS', chk.status === 200 ? '' : errText(chk));
  const dueDate = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka' }).format(new Date(Date.now() + 7 * 86400000));
  // Part on credit: 100, or less for cheap products (real price lists), so the cash part stays above 0.
  const onCredit = Math.min(100, Math.floor((7 * unitPrice) / 2));
  const paidAtDoor = Math.round((7 * unitPrice - onCredit) * 100) / 100;
  const rep = await call('POST', `/mobile/me/memos/${mob.id}/delivery`, {
    outcome: 'PARTIAL', reason: 'Shop short of space', items: [{ order_item_id: mob.itemId, delivered_quantity: 7 }],
    collected_amount: paidAtDoor, payment_mode: 'credit', credit_due_date: dueDate,
  });
  record('25 field report: 7 of 10, part paid, rest on credit',
    rep.status === 200 && rep.data.delivery_status === 'PARTIALLY_DELIVERED' && Number(rep.data.delivered_amount) === 7 * unitPrice,
    rep.status === 200 ? `balance ${rep.data.balance_due}` : errText(rep));
  const w1 = await call('GET', '/mobile/me/wallet');
  record('26 wallet shows cash awaiting approval', w1.status === 200 && Number(w1.data.awaiting_approval_amount) >= paidAtDoor,
    w1.status === 200 ? `awaiting ${w1.data.awaiting_approval_amount}` : errText(w1));

  token = adminToken;
  const assignedList = await call('GET', '/orders/assigned');
  const seen = list(assignedList.data).find((x) => x.id === mob.id);
  record('27 depot sees the field report', seen?.field_outcome === 'PARTIAL' && seen?.items?.[0]?.reported_delivered_quantity === 7,
    seen ? `${seen.field_outcome}, collected ${seen.field_collected_amount}` : 'not listed');
  const appr = await call('POST', '/orders/assigned/approve-delivery', {
    loading_number: mob.loading, memos: [{ memo_number: mob.memo, items: [{ order_item_id: mob.itemId, delivered_quantity: 7 }] }],
  });
  record('28 depot approves from the report', appr.status === 200 && appr.data.returns_pending === 1, appr.status === 200 ? appr.data.message : errText(appr));

  token = daLogin.data.access_token;
  const after = await call('GET', `/mobile/me/memos/${mob.id}`);
  record('29 cash at the door recorded, balance on credit',
    after.data?.collection_status === 'CREDIT' && Number(after.data?.collected_amount) === paidAtDoor && Number(after.data?.balance_due) === onCredit,
    `${after.data?.collection_status} collected ${after.data?.collected_amount} balance ${after.data?.balance_due}`);
  const cc = await call('GET', '/mobile/me/credit-chemists');
  const ccRow = list(cc.data).find((r) => r.customer_code === customer.code);
  record('30 credit chemists list the customer', Boolean(ccRow) && Number(ccRow.credit_amount) >= onCredit, ccRow ? `credit ${ccRow.credit_amount}` : errText(cc));
  const later = await call('POST', `/mobile/me/memos/${mob.id}/collect`, { amount: onCredit, note: 'credit cleared' });
  record('31 collect the credit later', later.status === 200 && later.data.collection_status === 'COLLECTED' && Number(later.data.balance_due) === 0,
    later.status === 200 ? later.data.collection_status : errText(later));
  const w2 = await call('GET', '/mobile/me/wallet');
  const toBank = Number(w2.data?.undeposited_amount || 0);
  record('32 wallet: collected cash waiting for deposit', toBank >= 7 * unitPrice, `undeposited ${toBank}`);
  const dep = await call('POST', '/mobile/me/deposits', { method: 'Rocket', amount: toBank, transaction_number: `RK-${Date.now()}`, note: 'lifecycle-check' });
  record('33 deposit from the app (Rocket)', dep.status === 201 && dep.data.status === 'PENDING', dep.status === 201 ? dep.data.deposit_number : errText(dep));
  const route2 = await call('GET', '/mobile/me/route');
  record('34 my route lists the stop', route2.status === 200 && route2.data.stops?.some((s) => s.memo_ids.includes(mob.id)), route2.status === 200 ? `${route2.data.total_stops} stop(s)` : errText(route2));
  const rets = await call('GET', '/mobile/me/returns');
  const back = list(rets.data).find((r) => r.order_id === mob.id);
  record('35 returns: 3 waiting for the depot check', back?.status === 'WAITING_CHECK' && Number(back.return_quantity) === 3,
    back ? `${back.status} ${back.return_quantity}` : errText(rets));
  const forbidden = await call('GET', '/orders');
  record('35b delivery role cannot open web order lists', forbidden.status === 403, `status ${forbidden.status}`);
  // The app sends its position while open (may be skipped if one was sent under a minute ago).
  const ping = await call('POST', '/mobile/me/location', { latitude: 23.8103, longitude: 90.4125, accuracy: 15 });
  record('35c app position accepted', ping.status === 200, ping.status === 200 ? (ping.data.recorded ? 'recorded' : 'skipped (sent recently)') : errText(ping));
  const perfMine = await call('GET', '/mobile/me/performance');
  record('35d app performance (target vs actual)', perfMine.status === 200 && Number.isInteger(perfMine.data?.actual_deliveries),
    perfMine.status === 200 ? `delivered ${perfMine.data.actual_deliveries} of ${perfMine.data.target_deliveries}` : errText(perfMine));
  token = adminToken;
  const recv = await call('GET', '/receivables/customers');
  record('36 receivables by customer', recv.status === 200 && Array.isArray(recv.data?.data), recv.status === 200 ? `${recv.data.data.length} customer(s)` : errText(recv));
  const map = await call('GET', '/tracking/live');
  const onMap = list(map.data).find((r) => r.employee_id === da.id);
  record('36b tracking map shows the delivery person', map.status === 200 && Boolean(onMap?.position),
    onMap?.position ? `${onMap.position.source} ${onMap.online ? 'online' : 'offline'}` : errText(map));
  const month = new Date().toISOString().slice(0, 7);
  const target = await call('PUT', '/performance/targets', {
    employee_id: da.id, month, target_deliveries: 40, target_collections: 30, target_amount: '50000',
  });
  const targets = await call('GET', `/performance/targets?month=${month}`);
  const targetRow = list(targets.data).find((r) => r.employee_id === da.id);
  record('36c delivery target saved and listed with actuals', target.status === 200 && targetRow?.target_deliveries === 40,
    targetRow ? `target 40, delivered ${targetRow.actual_deliveries}` : errText(target.status === 200 ? targets : target));

  // Sample/Gift and Export: draft -> submit -> approve (stock out, earliest expiry first) -> delivered; reject.
  token = adminToken;
  const docDepot = batch.depot_id || me.depot_id;
  const sg = await call('POST', '/sample-gift-deliveries', {
    document_kind: 'sample', delivery_date: today, depot_id: docDepot, recipient_name: 'Dr. Lifecycle',
    recipient_type: 'Doctor', items: [{ product_id: product.id, quantity: '2' }],
  });
  if (record('38 sample/gift draft created', sg.status === 201, sg.status === 201 ? sg.data.delivery_number : errText(sg))) {
    const sgSubmit = await call('POST', `/sample-gift-deliveries/${sg.data.id}/submit`, {});
    const sgApprove = await call('POST', `/sample-gift-deliveries/${sg.data.id}/approve`, {});
    const issued = list(sgApprove.data?.allocations).reduce((sum, a) => sum + Number(a.quantity), 0);
    record('38b sample/gift approved: stock issued', sgSubmit.status === 200 && sgApprove.status === 200 && issued === 2,
      sgApprove.status === 200 ? `issued ${issued} from ${list(sgApprove.data.allocations).map((a) => a.batch_number).join(', ')}` : errText(sgApprove.status === 200 ? sgSubmit : sgApprove));
    const sgDeliver = await call('POST', `/sample-gift-deliveries/${sg.data.id}/deliver`, {});
    record('38c sample/gift marked delivered', sgDeliver.status === 200 && sgDeliver.data?.status === 'Delivered', sgDeliver.data?.status || errText(sgDeliver));
  }
  const ex = await call('POST', '/export-deliveries', {
    delivery_date: today, depot_id: docDepot, destination_country: 'Malaysia', port_of_loading: 'Chattogram',
    port_of_discharge: 'Port Klang', items: [{ product_id: product.id, quantity: '1', unit_price: '1.00' }],
  });
  if (record('39 export draft created', ex.status === 201, ex.status === 201 ? ex.data.delivery_number : errText(ex))) {
    await call('POST', `/export-deliveries/${ex.data.id}/submit`, {});
    const noReason = await call('POST', `/export-deliveries/${ex.data.id}/reject`, {});
    const exReject = await call('POST', `/export-deliveries/${ex.data.id}/reject`, { reason: 'lifecycle-check' });
    record('39b export rejected only with a reason, no stock moved', noReason.status === 400 && exReject.data?.status === 'Rejected'
      && list(exReject.data?.allocations).length === 0, exReject.data?.status || errText(exReject));
  }
  const notices = await call('GET', '/dashboard/notifications');
  record('40 notifications for the signed-in user', notices.status === 200 && Array.isArray(notices.data?.items),
    notices.status === 200 ? notices.data.items.map((n) => `${n.id}:${n.count}`).join(', ') || 'none' : errText(notices));

  const consistency = await call('GET', '/stock/maintenance/consistency-check');
  const money = await call('GET', '/billing/consistency-check');
  const newIssues = (money.data?.issues || []).filter((i) => !knownIssues.has(issueKey(i)));
  record('42 money consistency check (no new issues from these flows)', money.status === 200 && newIssues.length === 0,
    money.status === 200 ? `${money.data.checked_orders} orders, ${money.data.checked_deposits} deposits; new issues ${newIssues.length}${newIssues.length ? ': ' + newIssues.slice(0, 3).map((i) => i.type).join(', ') : ''}; already present ${knownIssues.size}` : errText(money));
  record('41 stock consistency check', consistency.status === 200 && consistency.data?.ok === true,
    consistency.status === 200 ? `${consistency.data.checked_batches} batches, ${consistency.data.issue_count} issue(s)` : errText(consistency));
}

main()
  .catch((e) => record('unexpected error', false, e.message))
  .finally(() => {
    const failed = results.filter((r) => !r.ok).length;
    console.log(`\n${results.length - failed}/${results.length} checks passed`);
    process.exit(failed ? 1 : 0);
  });
