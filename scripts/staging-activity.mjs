#!/usr/bin/env node
// Adds a LOT of realistic TEST activity on top of scripts/staging-data.mjs, through the real API only
// (same business flows as the screens and the delivery app, so stock and money stay consistent).
// Every section gets data in every state: orders from new to reconciled, receipts, transfers,
// samples/gifts, exports, adjustments, deposits, trips, expenses, targets, live positions.
//
//   ADMIN_EMAIL=... ADMIN_PASSWORD=... STAGING_PASSWORD=... node scripts/staging-activity.mjs --base http://127.0.0.1:9091/api
//
// STAGING_PASSWORD is the password of the staging test accounts (and of the accounts this adds).
// It can be run again: master data is updated in place, activity is added again.
// Never run it against production: it creates fake customers, orders and stock.

const args = process.argv.slice(2);
const BASE = args.includes('--base') ? args[args.indexOf('--base') + 1] : 'http://127.0.0.1:9091/api';
const { ADMIN_EMAIL, ADMIN_PASSWORD, STAGING_PASSWORD: P } = process.env;
if (/renata|118\.179\.223\.42|https:/.test(BASE) && !process.env.DMS_ALLOW_REMOTE) {
  console.error(`Refusing to load test activity into ${BASE}.`);
  process.exit(2);
}
if (!ADMIN_EMAIL || !ADMIN_PASSWORD || !P || P.length < 8) {
  console.error('Set ADMIN_EMAIL, ADMIN_PASSWORD and STAGING_PASSWORD (at least 8 characters).');
  process.exit(2);
}

// ---------------------------------------------------------------- helpers
const tokens = {};
let who = 'admin';
let failed = 0;
const counts = {};
async function call(method, path, body, form) {
  const res = await fetch(BASE + path, {
    method,
    headers: { ...(form ? {} : { 'Content-Type': 'application/json' }), ...(tokens[who] ? { Authorization: `Bearer ${tokens[who]}` } : {}) },
    body: form || (body === undefined ? undefined : JSON.stringify(body)),
  });
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = text; }
  return { status: res.status, data };
}
/** Call as `as`; if that role may not do it (403), the administrator does it. */
async function act(as, method, path, body) {
  const before = who; who = as;
  let r = await call(method, path, body);
  if (r.status === 403 && as !== 'admin') { who = 'admin'; r = await call(method, path, body); }
  who = before;
  return r;
}
const ok = (r) => r.status >= 200 && r.status < 300;
const err = (r) => `${r.status} ${(typeof r.data === 'string' ? r.data : JSON.stringify(r.data?.detail ?? r.data)).slice(0, 220)}`;
function tally(label, r, quiet = true) {
  const good = ok(r);
  counts[label] = counts[label] || { ok: 0, fail: 0, last: '' };
  counts[label][good ? 'ok' : 'fail'] += 1;
  if (!good) { counts[label].last = err(r); failed += 1; }
  if (!quiet || !good) console.log(`${good ? 'OK  ' : 'FAIL'} ${label}${good ? '' : `  ${err(r)}`}`);
  return good;
}
const list = (d) => (Array.isArray(d) ? d : d?.items || d?.data || d?.results || []);
const csv = (rows) => rows.map((r) => r.map((v) => `"${String(v ?? '').replace(/"/g, '""')}"`).join(',')).join('\n') + '\n';
async function importFile(kind, header, rows) {
  const form = () => { const f = new FormData(); f.append('file', new Blob([csv([header, ...rows])], { type: 'text/csv' }), `${kind}.csv`); return f; };
  who = 'admin';
  const preview = await call('POST', `/imports/${kind}/preview`, undefined, form());
  const bad = (preview.data?.rows || []).filter((r) => (r.errors || []).length);
  if (bad.length) { failed += 1; console.log(`FAIL preview ${kind}: ${JSON.stringify(bad.slice(0, 2)).slice(0, 400)}`); return; }
  const commit = await call('POST', `/imports/${kind}/commit`, undefined, form());
  tally(`import ${kind}`, commit, false);
}
const dhaka = (offsetDays = 0) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka' }).format(new Date(Date.now() + offsetDays * 864e5));
const today = dhaka(0);
const month = today.slice(0, 7);
let seed = Date.now() % 2147483647;
const rand = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
const pick = (arr) => arr[Math.floor(rand() * arr.length)];
const between = (lo, hi) => lo + Math.floor(rand() * (hi - lo + 1));
const chunk = (arr, n) => arr.reduce((out, x, i) => (i % n ? out[out.length - 1].push(x) : out.push([x]), out), []);

async function login(name, body) {
  const before = who;
  who = name;
  const r = await call('POST', '/auth/login', body);
  who = before;
  if (!tally(`login ${name}`, r, false)) return false;
  tokens[name] = r.data.access_token;
  return r.data.user;
}

// ---------------------------------------------------------------- 0. logins
const admin = await login('admin', { email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
if (!admin) process.exit(1);
who = 'admin';
const depotList = list((await call('GET', '/depots')).data);
const DHK = depotList.find((d) => d.code === 'DEPOT-0001');
const CTG = depotList.find((d) => d.code === 'DEPOT-0002');
if (!DHK || !CTG) { console.log('FAIL depots DEPOT-0001 / DEPOT-0002 not found: run scripts/staging-data.mjs first'); process.exit(1); }

// ---------------------------------------------------------------- 1. master data (imports update in place)
const newProducts = [
  ['0500109', 'Napa 500 mg Tablet', 'Paracetamol', 'Analgesic', '1.20'], ['0500110', 'Napa Extra Tablet', 'Paracetamol + Caffeine', 'Analgesic', '2.50'],
  ['0500111', 'Seclo 20 mg Capsule', 'Omeprazole', 'Gastro', '6.00'], ['0500112', 'Losectil 20 mg Capsule', 'Omeprazole', 'Gastro', '5.50'],
  ['0500113', 'Monas 10 mg Tablet', 'Montelukast', 'Respiratory', '16.00'], ['0500114', 'Alatrol 10 mg Tablet', 'Cetirizine', 'Antihistamine', '3.00'],
  ['0500115', 'Amodis 400 mg Tablet', 'Metronidazole', 'Antibiotic', '2.25'], ['0500116', 'Ciprocin 500 mg Tablet', 'Ciprofloxacin', 'Antibiotic', '15.00'],
  ['0500117', 'Cef-3 200 mg Capsule', 'Cefixime', 'Antibiotic', '45.00'], ['0500118', 'Bizoran 5/20 Tablet', 'Amlodipine + Olmesartan', 'Cardiac', '14.00'],
  ['0500119', 'Osartil 50 mg Tablet', 'Losartan', 'Cardiac', '8.00'], ['0500120', 'Rosuva 10 mg Tablet', 'Rosuvastatin', 'Cardiac', '20.00'],
  ['0500121', 'Comet 500 mg Tablet', 'Metformin', 'Diabetes', '4.00'], ['0500122', 'Glipita 50 mg Tablet', 'Sitagliptin', 'Diabetes', '28.00'],
  ['0500123', 'Thyrox 50 mcg Tablet', 'Levothyroxine', 'Hormone', '2.00'], ['0500124', 'Neuro-B Tablet', 'Vitamin B1-B6-B12', 'Supplement', '8.50'],
  ['0500125', 'Ferrovit Capsule', 'Iron + Folic acid', 'Supplement', '3.50'], ['0500126', 'Xinc Syrup 100 ml', 'Zinc', 'Supplement', '45.00'],
  ['0500127', 'Tusca Syrup 100 ml', 'Dextromethorphan', 'Respiratory', '65.00'], ['0500128', 'Ventolin Inhaler', 'Salbutamol', 'Respiratory', '280.00'],
  ['0500129', 'Fungidal Cream 10 g', 'Clotrimazole', 'Dermatology', '55.00'], ['0500130', 'Ace Plus Tablet', 'Paracetamol + Caffeine', 'Analgesic', '2.50'],
];
await importFile('products', ['product_code', 'name', 'generic_name', 'category', 'unit_of_measure', 'trade_price', 'cold_chain'],
  newProducts.map(([c, n, g, cat, tp]) => [c, n, g, cat, 'PCS', tp, 'no']));

const shopWords = ['Medical Hall', 'Pharmacy', 'Drug House', 'Medicine Corner', 'Pharma', 'Chemist', 'Medicare', 'Health Point'];
const names = ['Rahman', 'Islam', 'Hossain', 'Ahmed', 'Akter', 'Uddin', 'Khan', 'Chowdhury', 'Sarkar', 'Begum', 'Mia', 'Das', 'Roy', 'Karim', 'Haque', 'Sultana'];
const firsts = ['Abdul', 'Mohammad', 'Nasir', 'Rina', 'Shahin', 'Faruk', 'Taslima', 'Jamal', 'Kabir', 'Nazma', 'Rubel', 'Salma', 'Babul', 'Shirin', 'Liton', 'Mitu'];
const dhkAreas = [['DHK-03', 'Badda'], ['DHK-03', 'Rampura'], ['DHK-03', 'Banasree'], ['DHK-04', 'Mohammadpur'], ['DHK-04', 'Shyamoli'], ['DHK-04', 'Savar'],
  ['DHK-01', 'Lalbagh'], ['DHK-01', 'Azimpur'], ['DHK-02', 'Mirpur'], ['DHK-02', 'Uttara']];
const ctgAreas = [['CTG-01', 'Kotwali'], ['CTG-01', 'Chawkbazar'], ['CTG-02', 'Agrabad'], ['CTG-02', 'Patenga'], ['CTG-02', 'Halishahar']];
const newCustomers = [];
for (let i = 0; i < 26; i += 1) {
  const [route, area] = dhkAreas[i % dhkAreas.length];
  newCustomers.push([`05205${String(10 + i).padStart(2, '0')}`, `${area} ${pick(shopWords)}`, i % 7 === 0 ? 'Chain' : 'Retailer', `${pick(firsts)} ${pick(names)}`,
    `0181${String(2000000 + i).padStart(7, '0')}`, `${between(1, 120)} ${area} Road`, 'Dhaka', 'Dhaka', 'Dhaka', area,
    String(i % 5 === 0 ? 0 : between(2, 20) * 10000), String(i % 5 === 0 ? 0 : pick([7, 10, 15, 30])), i % 5 === 0 ? 'no' : 'yes', route]);
}
for (let i = 0; i < 16; i += 1) {
  const [route, area] = ctgAreas[i % ctgAreas.length];
  newCustomers.push([`05206${String(10 + i).padStart(2, '0')}`, `${area} ${pick(shopWords)}`, 'Retailer', `${pick(firsts)} ${pick(names)}`,
    `0181${String(3000000 + i).padStart(7, '0')}`, `${between(1, 90)} ${area}`, 'Chattogram', 'Chattogram', 'Chattogram', area,
    String(i % 4 === 0 ? 0 : between(2, 15) * 10000), String(i % 4 === 0 ? 0 : pick([7, 15])), i % 4 === 0 ? 'no' : 'yes', route]);
}
await importFile('customers', ['customer_code', 'name', 'type', 'owner_name', 'phone', 'address', 'city', 'division', 'district', 'thana', 'credit_limit', 'payment_days', 'credit_allowed'],
  newCustomers.map((c) => c.slice(0, 13)));
await importFile('routes', ['route_code', 'name', 'depot_code', 'distance', 'avg_time', 'status'], [
  ['DHK-03', 'Dhaka East (Badda - Banasree)', DHK.code, '21 km', '5 h', 'Active'],
  ['DHK-04', 'Dhaka West (Mohammadpur - Savar)', DHK.code, '35 km', '7 h', 'Active'],
  ['CTG-02', 'Chattogram Port (Agrabad - Patenga)', CTG.code, '26 km', '6 h', 'Active'],
]);
const seq = {};
await importFile('route_stops', ['route_code', 'sequence', 'customer_code', 'latitude', 'longitude'],
  newCustomers.map((c) => {
    const route = c[13]; seq[route] = (seq[route] || (route.startsWith('DHK-0') && Number(route.slice(-1)) <= 2 ? 3 : route === 'CTG-01' ? 2 : 0)) + 1;
    const [lat, lng] = route.startsWith('CTG') ? [22.33 + rand() * 0.05, 91.80 + rand() * 0.05] : [23.72 + rand() * 0.14, 90.35 + rand() * 0.1];
    return [route, String(seq[route]), c[0], lat.toFixed(4), lng.toFixed(4)];
  }));
await importFile('employees', ['first_name', 'last_name', 'phone', 'email', 'role', 'depot_code', 'designation', 'department', 'password'], [
  ['Ctg', 'Order Entry', '01710000022', 'orders.ctg@staging.test', 'user', CTG.code, 'Sales Officer (PSO)', 'Distribution', P],
  ['Sohel', 'Delivery', '01710000013', '', 'delivery', DHK.code, 'Delivery Assistant', 'Distribution', P],
  ['Mamun', 'Delivery', '01710000014', '', 'delivery', DHK.code, 'Delivery Assistant', 'Distribution', P],
  ['Rubel', 'Delivery', '01710000032', '', 'delivery', CTG.code, 'Delivery Assistant', 'Distribution', P],
]);

who = 'admin';
const have = async (path) => JSON.stringify(list((await call('GET', path)).data));
const haveVehicles = await have('/vehicles'); const haveDrivers = await have('/drivers');
const haveDoctors = await have('/doctors'); const haveShops = await have('/chemist-shops'); const haveVendors = await have('/vendors');
for (const [vid, reg, depot] of [['VH-DHK-3', 'DHAKA-METRO-NA-1103', DHK], ['VH-DHK-4', 'DHAKA-METRO-THA-1104', DHK], ['VH-CTG-2', 'CTG-METRO-NA-2102', CTG]]) {
  if (haveVehicles.includes(reg)) continue;
  tally('vehicle', await call('POST', '/vehicles/', { vehicle_id: vid, vehicle_type: pick(['Covered Van', 'Pickup']), registration_number: reg, depot_id: depot.id, capacity: 1200 }));
}
for (const [id, first, lic] of [['DRV-004', 'Selim', 'DK-0451204'], ['DRV-005', 'Hanif', 'DK-0451205'], ['DRV-006', 'Babul', 'CT-0782206']]) {
  if (haveDrivers.includes(lic)) continue;
  tally('driver', await call('POST', '/drivers/', { driver_id: id, first_name: first, last_name: 'Driver', license_number: lic, contact: '0181100' + id.slice(-4) }));
}
const specs = ['Medicine', 'Cardiology', 'Paediatrics', 'Gynaecology', 'Diabetology', 'ENT', 'Dermatology', 'Orthopaedics'];
for (let i = 0; i < 12; i += 1) {
  if (haveDoctors.includes(`BMDC-A-${40100 + i}`)) continue;
  tally('doctor', await call('POST', '/doctors', { name: `Dr. ${pick(firsts)} ${pick(names)}`, specialization: specs[i % specs.length],
    registration_number: `BMDC-A-${40100 + i}`, qualification: 'MBBS, FCPS', phone: `0171${String(5000000 + i).padStart(7, '0')}`, city: i % 3 ? 'Dhaka' : 'Chattogram' }));
}
for (let i = 0; i < 10; i += 1) {
  if (haveShops.includes(`DL-${70000 + i}`)) continue;
  tally('chemist shop', await call('POST', '/chemist-shops', { name: `${pick(['New', 'Al-Amin', 'Modern', 'Janata', 'Sabbir'])} ${pick(shopWords)} ${i + 1}`,
    owner_name: `${pick(firsts)} ${pick(names)}`, license_number: `DL-${70000 + i}`, phone: `0191${String(4000000 + i).padStart(7, '0')}`, city: i % 3 ? 'Dhaka' : 'Chattogram' }));
}
for (const [n, city] of [['Renata Packaging Unit', 'Dhaka'], ['Bengal Glass Works', 'Gazipur'], ['Akij Printing & Packaging', 'Dhaka'], ['Chattogram Cold Chain Ltd', 'Chattogram'], ['Mirpur Carton Supply', 'Dhaka']]) {
  if (haveVendors.includes(n)) continue;
  tally('vendor', await call('POST', '/vendors/', { name: n, city, phone: `0161${between(1000000, 9999999)}`, is_active: true }));
}

// ---------------------------------------------------------------- 2. people and catalogue as the API sees them
const employees = list((await call('GET', '/employees/')).data);
const byPhone = (ph) => employees.find((e) => (e.phone || '').endsWith(ph.slice(1)));
const das = {
  DHK: ['01710000011', '01710000012', '01710000013', '01710000014'].map(byPhone).filter(Boolean),
  CTG: ['01710000031', '01710000032'].map(byPhone).filter(Boolean),
};
const pso = { DHK: employees.find((e) => e.email === 'orders.dhaka@staging.test'), CTG: employees.find((e) => e.email === 'orders.ctg@staging.test') || employees.find((e) => e.email === 'manager.ctg@staging.test') };
for (const [key, mail] of [['mgrDHK', 'manager.dhaka@staging.test'], ['mgrCTG', 'manager.ctg@staging.test'], ['ordDHK', 'orders.dhaka@staging.test'], ['ordCTG', 'orders.ctg@staging.test']]) {
  await login(key, { email: mail, password: P });
}
who = 'admin';
const products = list((await call('GET', '/products')).data).filter((p) => p.is_active !== false);
const vehicles = list((await call('GET', '/vehicles')).data);
const vehOf = (depot) => vehicles.filter((v) => v.depot_id === depot.id);
const routes = list((await call('GET', '/routes')).data);
const routeCode = (r) => r.route_id || r.code;
const customers = list((await call('GET', '/customers')).data).filter((c) => c.is_active !== false);
console.log(`master data: ${products.length} products, ${customers.length} customers, ${routes.length} routes, ${das.DHK.length + das.CTG.length} delivery persons`);

// ---------------------------------------------------------------- 3. stock in: factory receipts (approved), some left pending
const receiptItem = (p, batch, expiry, qty) => ({
  legacy_code: p.old_code || p.code, item_code: p.new_code || p.code, item_name: p.name, pack_size: p.pack_size || '', uom: 'PCS',
  batch_number: batch, expiry_date: expiry, depot_quantity: String(qty), number_of_ifc: '0', ifc_per_full_mc: '0', number_of_full_mc: '0', ifc_in_loose_mc: '0',
});
let batchNo = 100000 + (Math.floor(Date.now() / 1000) % 80000) * 10;
for (const [depot, mgr, share] of [[DHK, 'mgrDHK', 1], [CTG, 'mgrCTG', 0.5]]) {
  for (const group of chunk(products, 6)) {
    const items = group.flatMap((p) => [receiptItem(p, String(batchNo += 1), dhaka(between(300, 720)), Math.round(between(30, 80) * 100 * share)),
      receiptItem(p, String(batchNo += 1), dhaka(between(90, 200)), Math.round(between(5, 20) * 100 * share))]);
    const r = await act(mgr, 'POST', '/product-receipts', { source_type: 'FACTORY', target_depot_id: depot.id, issued_date: today,
      tfa_number: 'Renata Factory, Mirpur', iso_number: 'RNT-MIR', shipment_mode: 'Truck', delivery_person: 'Factory driver', vehicle_info: 'DHAKA-METRO-TA-55' + between(10, 99), items });
    if (tally('factory receipt', r)) tally('approve receipt', await act('admin', 'POST', `/product-receipts/${r.data.id}/approve`, {}));
  }
  // Two receipts waiting for approval.
  for (let i = 0; i < 2; i += 1) {
    tally('pending receipt', await act(mgr, 'POST', '/product-receipts', { source_type: 'FACTORY', target_depot_id: depot.id, issued_date: today,
      tfa_number: 'Renata Factory, Rajendrapur', shipment_mode: 'Truck', remarks: 'Waiting for count check',
      items: [pick(products), pick(products)].map((p) => receiptItem(p, String(batchNo += 1), dhaka(400), between(2, 10) * 100)) }));
  }
}

// Batches with stock per depot (for order lines and documents).
const batchesOf = {};
for (const p of products) {
  const b = await call('GET', `/stock/maintenance/product/${p.id}/batches`);
  for (const x of list(b.data)) {
    if (Number(x.available_quantity) < 40 || (x.expiry_date && x.expiry_date <= today)) continue;
    (batchesOf[`${x.depot_id}:${p.id}`] ||= []).push(x);
  }
}
const stockFor = (depot) => products.map((p) => ({ p, batches: batchesOf[`${depot.id}:${p.id}`] || [] })).filter((x) => x.batches.length);

// ---------------------------------------------------------------- 4. orders through every stage
const price = (p) => Number(p.base_price || p.trade_price || 10);
async function createOrder(depotKey, depot, route, customer, creator, deliveryDate) {
  const lines = [];
  const used = new Set();
  for (let i = 0, n = between(1, 4); i < n; i += 1) {
    const s = pick(stockFor(depot));
    if (!s || used.has(s.p.id)) continue;
    used.add(s.p.id);
    const b = s.batches.reduce((a, c) => (Number(c.available_quantity) > Number(a.available_quantity) ? c : a));
    const qty = between(1, 6) * 5;
    if (Number(b.available_quantity) < qty + 20) continue;
    b.available_quantity = Number(b.available_quantity) - qty;
    lines.push({ product_code: s.p.old_code || s.p.code || s.p.sku, product_name: s.p.name, quantity: qty, free_goods: 0, total_quantity: qty,
      trade_price: price(s.p), unit_price: price(s.p), batch_number: b.batch_number, delivery_date: deliveryDate, selected: true });
  }
  if (!lines.length) return null;
  const P0 = pso[depotKey];
  const r = await act(creator, 'POST', '/orders', {
    customer_id: String(customer.id), customer_name: customer.name, customer_code: customer.code,
    pso_id: String(P0.id), pso_name: `${P0.first_name} ${P0.last_name || ''}`.trim(), pso_code: P0.employee_id,
    route_code: routeCode(route), route_name: route.name, delivery_date: deliveryDate, notes: 'staging test order', items: lines,
  });
  return tally('create order', r) ? r.data : null;
}
async function validate(mgr, id) {
  const v = await act(mgr, 'POST', '/orders/validate', { order_ids: [id] });
  if (!ok(v)) return tally('validate', v) && false;
  if (v.data?.orders?.[0]?.validation_status === 'PENDING_APPROVAL') {
    const e = await act(mgr, 'POST', `/orders/${id}/approve-exception`, { reason: 'Regular customer; manager approved' });
    if (!tally('approve credit exception', e)) return false;
  }
  return tally('validate', v);
}
const detail = async (id) => (await call('GET', `/orders/${id}`)).data || {};

// Customer -> route from the route stops (fall back to any route of the depot).
const stops = {};
for (const r of routes) {
  const s = await call('GET', `/transport/routes/${r.id}/stops`);
  for (const st of list(s.data)) stops[st.customer_id || st.customer?.id] = r;
}
const plan = [
  // [stage, share]: how many of each depot's orders end in each state
  ['new', 0.12], ['validated', 0.08], ['printed', 0.05], ['loaded', 0.08], ['field', 0.07], ['delivered', 0.12],
  ['partial', 0.06], ['postponed', 0.05], ['collected', 0.12], ['app_deposit', 0.07], ['complete', 0.18],
];
const memoMoney = {};
for (const [depotKey, depot, total, mgr, creator] of [['DHK', DHK, 110, 'mgrDHK', 'ordDHK'], ['CTG', CTG, 50, 'mgrCTG', 'ordCTG']]) {
  const depotRoutes = routes.filter((r) => r.depot_id === depot.id || String(routeCode(r)).startsWith(depotKey));
  const depotCustomers = customers.filter((c) => stops[c.id] && depotRoutes.includes(stops[c.id]));
  if (!depotRoutes.length || !depotCustomers.length) { console.log(`FAIL ${depotKey}: no routes/customers`); failed += 1; continue; }
  const daList = das[depotKey];
  const veh = vehOf(depot).length ? vehOf(depot) : vehicles;
  // DA per money stage, so each person's deposits only cover their own cash.
  const daFor = { complete: daList[0], collected: daList[1 % daList.length], app_deposit: daList[daList.length - 1] };
  const stageOrders = {};
  for (const [stage, share] of plan) {
    for (let i = 0; i < Math.round(total * share); i += 1) {
      const customer = pick(depotCustomers);
      const route = stops[customer.id];
      const o = await createOrder(depotKey, depot, route, customer, creator, stage === 'new' ? dhaka(between(0, 3)) : today);
      if (o) (stageOrders[stage] ||= []).push({ id: o.id, route, customer });
    }
  }
  console.log(`${depotKey}: ${Object.values(stageOrders).flat().length} orders created`);

  // Validate everything past "new".
  for (const [stage, orders] of Object.entries(stageOrders)) {
    if (stage === 'new') continue;
    for (const o of orders) o.valid = await validate(mgr, o.id);
  }
  // Print and assign per route in loadings of up to 4 memos.
  const loadings = [];
  for (const [stage, orders] of Object.entries(stageOrders)) {
    if (['new', 'validated'].includes(stage)) continue;
    const byRoute = {};
    for (const o of orders.filter((x) => x.valid)) (byRoute[routeCode(o.route)] ||= []).push(o);
    for (const [rc, group] of Object.entries(byRoute)) {
      for (const part of chunk(group, 4)) {
        const ids = part.map((o) => o.id);
        tally('print memos', await act(mgr, 'POST', '/orders/route-wise/print', { order_ids: ids, route_code: rc }));
        if (stage === 'printed') continue;
        const da = daFor[stage] || pick(daList);
        const a = await act(mgr, 'POST', '/orders/route-wise/assign', { order_ids: ids, employee_id: da.id, vehicle_id: pick(veh).id, route_code: rc });
        if (!tally('assign loading', a)) continue;
        const memos = [];
        for (const o of part) { const d = await detail(o.id); memos.push({ ...o, memo: d.memo_number, items: d.items || [] }); }
        loadings.push({ stage, loading: a.data.loading_number, da, memos, rc });
      }
    }
  }

  // Delivery outcomes.
  const daToken = async (da) => {
    const key = `da${da.id}`;
    if (!tokens[key]) await login(key, { phone: da.phone, password: P });
    return key;
  };
  for (const L of loadings) {
    if (L.stage === 'loaded' || L.stage === 'printed') continue;
    if (L.stage === 'field') {
      // The delivery app reports; the depot has not approved yet (shows the field report on Approve Deliveries).
      const k = await daToken(L.da);
      const ids = L.memos.map((m) => m.id);
      tally('app accept', await act(k, 'POST', '/mobile/me/memos/accept', { order_ids: ids }));
      for (const m of L.memos) {
        await act(k, 'POST', `/mobile/me/memos/${m.id}/check-in`, { latitude: 23.78, longitude: 90.4 });
        const full = rand() < 0.7;
        const items = m.items.map((it) => ({ order_item_id: it.id, delivered_quantity: full ? Number(it.total_quantity || it.quantity) : Math.floor(Number(it.total_quantity || it.quantity) / 2) }));
        const value = m.items.reduce((s, it, i) => s + items[i].delivered_quantity * Number(it.unit_price || it.trade_price || 0), 0);
        tally('app delivery report', await act(k, 'POST', `/mobile/me/memos/${m.id}/delivery`, {
          outcome: full ? 'FULL' : 'PARTIAL', reason: full ? undefined : 'Shop short of cash', items,
          collected_amount: Math.round(value * (full ? 1 : 0.5) * 100) / 100, payment_mode: full ? 'cash' : 'credit',
          credit_due_date: full ? undefined : dhaka(7),
        }));
      }
      continue;
    }
    const memos = L.memos.map((m) => {
      if (L.stage === 'postponed') return { memo_number: m.memo, delivered_quantity: 0, returned_quantity: m.items.reduce((s, it) => s + Number(it.total_quantity || it.quantity), 0) };
      const partial = L.stage === 'partial';
      return { memo_number: m.memo, items: m.items.map((it) => ({ order_item_id: it.id, delivered_quantity: partial ? Math.max(1, Math.floor(Number(it.total_quantity || it.quantity) * 0.6)) : Number(it.total_quantity || it.quantity) })) };
    });
    tally(`approve delivery (${L.stage})`, await act(mgr, 'POST', '/orders/assigned/approve-delivery', { loading_number: L.loading, memos }));
  }

  // Money: what each delivered memo is worth.
  const due = list((await act(mgr, 'GET', '/orders/remaining-cash-list')).data);
  for (const row of due) memoMoney[row.memo_number] = Number(row.total_amount || 0);
  for (const L of loadings.filter((x) => ['collected', 'complete', 'app_deposit'].includes(x.stage))) {
    const memos = L.memos.map((m) => {
      const amount = memoMoney[m.memo] || 0;
      // Some memos in "collected" are only part paid: they stay on Cash Still Due.
      const paid = L.stage === 'collected' && rand() < 0.35 ? Math.round(amount * 0.6 * 100) / 100 : amount;
      return { memo_number: m.memo, collected_amount: paid, remaining_amount: Math.round((amount - paid) * 100) / 100, deposited_amount: 0 };
    }).filter((m) => m.collected_amount > 0);
    if (memos.length) tally('collect cash', await act(mgr, 'POST', `/orders/remaining-cash/collect/${L.loading}`, { memos }));
  }
  // Deposits: "complete" person's cash is deposited and approved; "app_deposit" person deposits from the app (pending).
  const done = daFor.complete;
  const und = await act(mgr, 'GET', `/billing/undeposited-summary?collection_person_id=${done.id}`);
  const amount = Number(und.data?.undeposited_amount || 0);
  if (amount > 0) {
    const dep = await act(mgr, 'POST', '/billing/deposits', { deposit_date: today, collection_person_id: done.id, deposit_method: pick(['BRAC', 'bKash', 'Nagad']),
      deposit_amount: amount, transaction_number: `TXN-${Date.now()}`, remaining_amount: 0, total_collection_amount: amount, notes: 'staging test deposit' });
    if (tally('deposit', dep)) tally('approve deposit', await act('admin', 'POST', `/billing/deposits/${dep.data.id}/approve`, {}));
  }
  const k2 = await daToken(daFor.app_deposit);
  const w = await act(k2, 'GET', '/mobile/me/wallet');
  const toBank = Number(w.data?.undeposited_amount || 0);
  if (toBank > 0) tally('app deposit (pending)', await act(k2, 'POST', '/mobile/me/deposits', { method: pick(['bKash', 'Rocket', 'Nagad']), amount: toBank, transaction_number: `MB-${Date.now()}`, note: 'staging test' }));

  // Returns: verify about half of the partial-delivery returns.
  const rets = list((await act(mgr, 'GET', '/delivery-returns?status=REQUESTED')).data);
  for (const r of rets.slice(0, Math.ceil(rets.length / 2))) {
    tally('verify return', await act(mgr, 'POST', `/delivery-returns/${r.id}/verify`, { received_quantity: Number(r.expected_return_quantity) }));
  }
  // Reconciliation for two completed loadings, one approved.
  const completed = loadings.filter((x) => x.stage === 'complete').slice(0, 2);
  for (const [i, L] of completed.entries()) {
    const rec = await act(mgr, 'POST', `/reconciliation/create-from-assignment/${L.loading}`, {});
    const recId = rec.data?.id || rec.data?.reconciliation_id;
    if (tally('reconciliation', rec) && recId && tally('verify reconciliation', await act(mgr, 'POST', `/reconciliation/${recId}/verify`, {})) && i === 0) {
      // Variances (e.g. cash short) need a note before approval, as on the Reconciliation screen.
      const full = await act(mgr, 'GET', `/reconciliation/${recId}`);
      for (const v of list(full.data?.variances).filter((x) => !x.resolved && x.status !== 'RESOLVED')) {
        tally('resolve variance', await act(mgr, 'POST', `/reconciliation/${recId}/variances/${v.id}/resolve`, { note: 'Checked with the delivery person; balance follows tomorrow' }));
      }
      tally('approve reconciliation', await act('admin', 'POST', `/reconciliation/${recId}/approve`, {}));
    }
  }
  // Live positions for the tracking map.
  for (const [i, da] of daList.entries()) {
    const k = await daToken(da);
    const [lat, lng] = depotKey === 'CTG' ? [22.33 + i * 0.01, 91.81 + i * 0.01] : [23.75 + i * 0.02, 90.38 + i * 0.015];
    tally('location ping', await act(k, 'POST', '/mobile/me/location', { latitude: lat, longitude: lng, accuracy: 12 }));
  }
}

// ---------------------------------------------------------------- 5. samples & gifts, exports, depot transfers
for (const [depot, mgr] of [[DHK, 'mgrDHK'], [CTG, 'mgrCTG']]) {
  const docs = [['sample', 'Delivered'], ['sample', 'Delivered'], ['gift', 'Approved'], ['sample', 'Submitted'], ['gift', 'Draft'], ['sample', 'Rejected']];
  for (const [kind, end] of docs) {
    const items = [pick(stockFor(depot)), pick(stockFor(depot))].filter(Boolean).map((s) => ({ product_id: s.p.id, quantity: String(between(2, 10)) }));
    const d = await act(mgr, 'POST', '/sample-gift-deliveries', { document_kind: kind, delivery_date: today, depot_id: depot.id,
      recipient_name: `Dr. ${pick(firsts)} ${pick(names)}`, recipient_type: 'Doctor', items });
    if (!tally('sample/gift draft', d) || end === 'Draft') continue;
    tally('sample/gift submit', await act(mgr, 'POST', `/sample-gift-deliveries/${d.data.id}/submit`, {}));
    if (end === 'Submitted') continue;
    if (end === 'Rejected') { tally('sample/gift reject', await act('admin', 'POST', `/sample-gift-deliveries/${d.data.id}/reject`, { reason: 'Not in this month\'s plan' })); continue; }
    tally('sample/gift approve', await act('admin', 'POST', `/sample-gift-deliveries/${d.data.id}/approve`, {}));
    if (end === 'Delivered') tally('sample/gift deliver', await act(mgr, 'POST', `/sample-gift-deliveries/${d.data.id}/deliver`, {}));
  }
}
for (const [end, country, port] of [['Delivered', 'Malaysia', 'Port Klang'], ['Approved', 'Myanmar', 'Yangon'], ['Submitted', 'Sri Lanka', 'Colombo'], ['Draft', 'Nepal', 'Birgunj'], ['Rejected', 'Kenya', 'Mombasa']]) {
  const items = [pick(stockFor(DHK)), pick(stockFor(DHK))].filter(Boolean).map((s) => ({ product_id: s.p.id, quantity: String(between(20, 60)), unit_price: String(price(s.p)) }));
  const ex = await act('mgrDHK', 'POST', '/export-deliveries', { delivery_date: today, depot_id: DHK.id, destination_country: country, port_of_loading: 'Chattogram', port_of_discharge: port, items });
  if (!tally('export draft', ex) || end === 'Draft') continue;
  tally('export submit', await act('mgrDHK', 'POST', `/export-deliveries/${ex.data.id}/submit`, {}));
  if (end === 'Submitted') continue;
  if (end === 'Rejected') { tally('export reject', await act('admin', 'POST', `/export-deliveries/${ex.data.id}/reject`, { reason: 'Buyer LC not received' })); continue; }
  tally('export approve', await act('admin', 'POST', `/export-deliveries/${ex.data.id}/approve`, {}));
  if (end === 'Delivered') tally('export deliver', await act('mgrDHK', 'POST', `/export-deliveries/${ex.data.id}/deliver`, {}));
}
for (const end of ['Received', 'Received', 'Approved', 'Pending', 'Pending']) {
  const items = [pick(stockFor(DHK)), pick(stockFor(DHK))].filter(Boolean).map((s) => {
    const b = s.batches[0];
    return { product_id: s.p.id, batch_number: b.batch_number, expiry_date: b.expiry_date, quantity: String(between(5, 20) * 10), unit_price: String(price(s.p)) };
  });
  const t = await act('mgrDHK', 'POST', '/depot-transfers/', { transfer_date: today, from_depot_id: DHK.id, to_depot_id: CTG.id, vehicle_id: pick(vehOf(DHK))?.id,
    driver_name: 'Selim Driver', transfer_note: 'Monthly top-up for Chattogram', items });
  if (!tally('depot transfer', t) || end === 'Pending') continue;
  tally('approve transfer', await act('admin', 'POST', `/depot-transfers/${t.data.id}/approve`, {}));
  if (end === 'Received') tally('receive transfer', await act('mgrCTG', 'POST', `/depot-transfers/${t.data.id}/receive`, {}));
}

// ---------------------------------------------------------------- 6. stock adjustments (pending and approved)
for (const [depot, mgr] of [[DHK, 'mgrDHK'], [CTG, 'mgrCTG']]) {
  for (const [type, reason, sign, approve] of [['Damaged', 'Carton damaged in the rain', -1, true], ['Expired', 'Expired strips removed', -1, true],
    ['Found', 'Cycle count found extra', 1, true], ['Damaged', 'Broken bottles', -1, false], ['Write Off', 'Cycle count short', -1, false], ['Correction', 'Batch label corrected', 1, false]]) {
    const s = pick(stockFor(depot));
    if (!s) continue;
    const a = await act(mgr, 'POST', '/stock/adjustments', { adjustment_date: today, depot_id: depot.id, adjustment_type: type, reason,
      items: [{ product_id: s.p.id, batch: s.batches[0].batch_number, quantity_change: String(sign * between(2, 12)) }] });
    if (tally('adjustment', a) && approve) tally('approve adjustment', await act('admin', 'POST', `/stock/adjustments/${a.data.id}/approve`, {}));
  }
}

// ---------------------------------------------------------------- 7. transport: trips from loadings, expenses; targets
who = 'admin';
tally('trips from loadings', await call('POST', '/transport/trips/backfill-from-orders', {}), false);
const trips = list((await call('GET', '/transport/trips')).data);
for (const t of trips.slice(0, 20)) {
  for (const [type, amt] of [['fuel', between(600, 1800)], ['toll', between(50, 200)], ...(rand() < 0.2 ? [['repair', between(500, 3000)]] : [])]) {
    tally('trip expense', await call('POST', '/transport/expenses', { trip_id: t.id, trip_number: t.trip_number, expense_type: type, amount: amt, expense_date: today, description: `${type} for ${t.trip_number || 'trip'}` }));
  }
}
for (const da of [...das.DHK, ...das.CTG]) {
  tally('target', await call('PUT', '/performance/targets', { employee_id: da.id, month, target_deliveries: between(100, 140), target_collections: between(60, 100), target_amount: between(15, 40) * 10000, notes: 'Staging test target' }));
}

// ---------------------------------------------------------------- 8. checks and summary
const cc = await call('GET', '/stock/maintenance/consistency-check');
const money = await call('GET', '/billing/consistency-check');
console.log('\nSummary (ok / failed):');
for (const [label, c] of Object.entries(counts)) console.log(`  ${label.padEnd(30)} ${String(c.ok).padStart(4)} / ${c.fail}${c.fail ? `   last error: ${c.last}` : ''}`);
console.log(`\nstock consistency: ${cc.data?.ok ? 'OK' : `${cc.data?.issue_count ?? '?'} issue(s)`}; money consistency: ${money.data?.ok ?? money.data?.issue_count === 0 ? 'OK' : `${money.data?.issue_count ?? '?'} issue(s)`}`);
console.log(failed ? `\n${failed} call(s) failed (see above).` : '\nTest activity loaded.');
process.exit(failed ? 1 : 0);
