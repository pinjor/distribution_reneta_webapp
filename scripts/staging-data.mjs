#!/usr/bin/env node
// Loads realistic TEST data into an EMPTY staging stack, the same way the real go-live data is loaded
// (screens' API for company/depots/vehicles/drivers, then the six Data Import files). For Phase 9 testing.
//
//   ADMIN_EMAIL=... ADMIN_PASSWORD=... STAGING_PASSWORD=... node scripts/staging-data.mjs --base http://127.0.0.1:9091/api
//
// STAGING_PASSWORD becomes the password of every test account it creates (min 8 characters).
// Never run it against production: it creates fake customers, staff and stock.

const args = process.argv.slice(2);
const BASE = args.includes('--base') ? args[args.indexOf('--base') + 1] : 'http://127.0.0.1:9091/api';
const { ADMIN_EMAIL, ADMIN_PASSWORD, STAGING_PASSWORD } = process.env;
if (/renata|118\.179\.223\.42|https:/.test(BASE) && !process.env.DMS_ALLOW_REMOTE) {
  console.error(`Refusing to load test data into ${BASE}.`);
  process.exit(2);
}
if (!ADMIN_EMAIL || !ADMIN_PASSWORD || !STAGING_PASSWORD || STAGING_PASSWORD.length < 8) {
  console.error('Set ADMIN_EMAIL, ADMIN_PASSWORD and STAGING_PASSWORD (at least 8 characters).');
  process.exit(2);
}

let token = '';
let failed = 0;
async function call(method, path, body, form) {
  const res = await fetch(BASE + path, {
    method,
    headers: { ...(form ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: form || (body === undefined ? undefined : JSON.stringify(body)),
  });
  const text = await res.text();
  let data; try { data = JSON.parse(text); } catch { data = text; }
  return { status: res.status, data };
}
function check(label, r, extra = '') {
  const ok = r.status >= 200 && r.status < 300;
  if (!ok) failed += 1;
  console.log(`${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? extra : `  ${r.status} ${JSON.stringify(r.data).slice(0, 300)}`}`);
  return ok;
}
const csv = (rows) => rows.map((r) => r.map((v) => `"${String(v ?? '').replace(/"/g, '""')}"`).join(',')).join('\n') + '\n';
async function importFile(kind, header, rows) {
  const form = () => { const f = new FormData(); f.append('file', new Blob([csv([header, ...rows])], { type: 'text/csv' }), `${kind}.csv`); return f; };
  const preview = await call('POST', `/imports/${kind}/preview`, undefined, form());
  const bad = (preview.data?.rows || []).filter((r) => (r.errors || []).length);
  if (bad.length) { failed += 1; console.log(`FAIL preview ${kind}: ${JSON.stringify(bad.slice(0, 3)).slice(0, 400)}`); return; }
  const commit = await call('POST', `/imports/${kind}/commit`, undefined, form());
  check(`import ${kind}`, commit, `  ${commit.data?.created ?? 0} created, ${commit.data?.updated ?? 0} updated`);
}
const day = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
const month = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka', year: 'numeric', month: '2-digit' }).format(new Date());

const login = await call('POST', '/auth/login', { email: ADMIN_EMAIL, password: ADMIN_PASSWORD });
if (!check('admin login', login)) process.exit(1);
token = login.data.access_token;

// ---- screens: company, depots, vehicles, drivers
const company = await call('POST', '/companies/', { name: 'Renata Limited (TEST)', code: 'RENATA', country: 'Bangladesh', city: 'Dhaka' });
check('company', company);
const depots = {};
// The depot screen sends a code (it is required); DEPOT-NNNN matches what the server would assign.
for (const [key, name, city, code] of [['DHK', 'Dhaka Central Depot', 'Dhaka', 'DEPOT-0001'], ['CTG', 'Chattogram Depot', 'Chattogram', 'DEPOT-0002']]) {
  const r = await call('POST', '/depots/', { name, code, company_id: company.data?.id, city });
  if (check(`depot ${name}`, r, `  code ${r.data?.code}`)) depots[key] = r.data;
}
for (const [vid, reg, key] of [['VH-DHK-1', 'DHAKA-METRO-NA-1101', 'DHK'], ['VH-DHK-2', 'DHAKA-METRO-NA-1102', 'DHK'], ['VH-CTG-1', 'CTG-METRO-NA-2101', 'CTG']]) {
  check(`vehicle ${vid}`, await call('POST', '/vehicles/', { vehicle_id: vid, vehicle_type: 'Covered Van', registration_number: reg, depot_id: depots[key]?.id, capacity: 1500 }));
}
for (const [id, first, lic] of [['DRV-001', 'Kamal', 'DK-0451201'], ['DRV-002', 'Jamal', 'DK-0451202'], ['DRV-003', 'Rafiq', 'CT-0782203']]) {
  check(`driver ${id}`, await call('POST', '/drivers/', { driver_id: id, first_name: first, last_name: 'Driver', license_number: lic, contact: '0181100' + id.slice(-4) }));
}
const D = depots.DHK?.code; const C = depots.CTG?.code;

// ---- imports, in the go-live order
await importFile('products', ['product_code', 'name', 'generic_name', 'category', 'unit_of_measure', 'trade_price', 'cold_chain'], [
  ['0500101', 'Rolac 10 mg Tablet', 'Ketorolac', 'Analgesic', 'PCS', '12.00', 'no'],
  ['0500102', 'Maxpro 20 mg Capsule', 'Esomeprazole', 'Gastro', 'PCS', '7.00', 'no'],
  ['0500103', 'Fexo 120 mg Tablet', 'Fexofenadine', 'Antihistamine', 'PCS', '9.00', 'no'],
  ['0500104', 'Zymet 250 mg Tablet', 'Azithromycin', 'Antibiotic', 'PCS', '35.00', 'no'],
  ['0500105', 'Calbo-D Tablet', 'Calcium + Vitamin D', 'Supplement', 'PCS', '10.50', 'no'],
  ['0500106', 'Insulin Rapid 100 IU Vial', 'Insulin (human)', 'Diabetes', 'PCS', '520.00', 'yes'],
  ['0500107', 'Hep-B Vaccine 1 ml', 'Hepatitis B vaccine', 'Vaccine', 'PCS', '310.00', 'yes'],
  ['0500108', 'Oral Saline Sachet', 'ORS', 'Rehydration', 'PCS', '6.00', 'no'],
]);
await importFile('customers', ['customer_code', 'name', 'type', 'owner_name', 'phone', 'address', 'city', 'division', 'district', 'thana', 'credit_limit', 'payment_days', 'credit_allowed'], [
  ['0520501', 'Jononi Medical Hall', 'Retailer', 'Abdul Karim', '01811111101', '113 Nazimuddin Road', 'Dhaka', 'Dhaka', 'Dhaka', 'Lalbagh', '50000', '15', 'yes'],
  ['0520502', 'Shapla Pharmacy', 'Retailer', 'Nasima Akter', '01811111102', '20 Mirpur Road', 'Dhaka', 'Dhaka', 'Dhaka', 'Dhanmondi', '0', '0', 'no'],
  ['0520503', 'Lazz Pharma Mirpur', 'Chain', 'Store Manager', '01811111103', 'Section 10, Mirpur', 'Dhaka', 'Dhaka', 'Dhaka', 'Mirpur', '200000', '30', 'yes'],
  ['0520504', 'Arogga Drug House', 'Retailer', 'Selim Reza', '01811111104', '7 Kazipara', 'Dhaka', 'Dhaka', 'Dhaka', 'Mirpur', '2000', '7', 'yes'],
  ['0520505', 'Popular Medicine Corner', 'Retailer', 'Habib Ullah', '01811111105', '45 Shantinagar', 'Dhaka', 'Dhaka', 'Dhaka', 'Paltan', '30000', '15', 'yes'],
  ['0520506', 'Moon Pharmacy Uttara', 'Retailer', 'Moniruzzaman', '01811111106', 'Sector 7, Uttara', 'Dhaka', 'Dhaka', 'Dhaka', 'Uttara', '25000', '10', 'yes'],
  ['0520601', 'Chittagong Medical Store', 'Retailer', 'Arif Chowdhury', '01811111201', '12 Anderkilla', 'Chattogram', 'Chattogram', 'Chattogram', 'Kotwali', '40000', '15', 'yes'],
  ['0520602', 'Agrabad Pharmacy', 'Retailer', 'Jahangir Alam', '01811111202', 'Agrabad C/A', 'Chattogram', 'Chattogram', 'Chattogram', 'Double Mooring', '0', '0', 'no'],
]);
await importFile('routes', ['route_code', 'name', 'depot_code', 'distance', 'avg_time', 'status'], [
  ['DHK-01', 'Dhaka South (Lalbagh - Paltan)', D, '18 km', '5 h', 'Active'],
  ['DHK-02', 'Dhaka North (Mirpur - Uttara)', D, '32 km', '6 h', 'Active'],
  ['CTG-01', 'Chattogram City', C, '22 km', '5 h', 'Active'],
]);
await importFile('route_stops', ['route_code', 'sequence', 'customer_code', 'latitude', 'longitude'], [
  ['DHK-01', '1', '0520501', '23.7186', '90.3884'], ['DHK-01', '2', '0520502', '23.7461', '90.3742'], ['DHK-01', '3', '0520505', '23.7384', '90.4152'],
  ['DHK-02', '1', '0520503', '23.8070', '90.3686'], ['DHK-02', '2', '0520504', '23.7969', '90.3746'], ['DHK-02', '3', '0520506', '23.8697', '90.3990'],
  ['CTG-01', '1', '0520601', '22.3402', '91.8342'], ['CTG-01', '2', '0520602', '22.3260', '91.8124'],
]);
const P = STAGING_PASSWORD;
const staff = [
  ['Dhaka', 'Manager', '01710000001', 'manager.dhaka@staging.test', 'manager', D, 'Depot Manager'],
  ['Dhaka', 'Order Entry', '01710000002', 'orders.dhaka@staging.test', 'user', D, 'Sales Officer (PSO)'],
  ['Dhaka', 'Warehouse', '01710000003', 'warehouse.dhaka@staging.test', 'warehouse', D, 'Store Keeper'],
  ['Dhaka', 'Transport', '01710000004', 'transport.dhaka@staging.test', 'transport', D, 'Transport Officer'],
  ['Dhaka', 'Billing', '01710000005', 'billing.dhaka@staging.test', 'billing', D, 'Billing Officer'],
  ['Dhaka', 'Finance', '01710000006', 'finance.dhaka@staging.test', 'finance', D, 'Accounts Officer'],
  ['Rahim', 'Delivery', '01710000011', '', 'delivery', D, 'Delivery Assistant'],
  ['Karim', 'Delivery', '01710000012', '', 'delivery', D, 'Delivery Assistant'],
  ['Ctg', 'Manager', '01710000021', 'manager.ctg@staging.test', 'manager', C, 'Depot Manager'],
  ['Sumon', 'Delivery', '01710000031', '', 'delivery', C, 'Delivery Assistant'],
];
await importFile('employees', ['first_name', 'last_name', 'phone', 'email', 'role', 'depot_code', 'designation', 'department', 'password'],
  staff.map(([f, l, ph, em, role, dep, des]) => [f, l, ph, em, role, dep, des, 'Distribution', P]));
await importFile('opening_stock', ['depot_code', 'product_code', 'batch_number', 'expiry_date', 'manufacturing_date', 'quantity'], [
  // Two batches each in Dhaka: the near-expiry one must be picked first (FEFO).
  [D, '0500101', '25101', day(45), day(-300), '200'], [D, '0500101', '25102', day(500), day(-30), '2000'],
  [D, '0500102', '25201', day(60), day(-300), '300'], [D, '0500102', '25202', day(540), day(-20), '3000'],
  [D, '0500103', '25301', day(400), day(-60), '1500'],
  [D, '0500104', '25401', day(380), day(-90), '800'],
  [D, '0500105', '25501', day(450), day(-40), '2500'],
  [D, '0500106', '25601', day(120), day(-50), '60'],
  [D, '0500107', '25701', day(200), day(-30), '40'],
  [D, '0500108', '25801', day(600), day(-10), '5'],   // deliberately short: ordering more must be refused
  [C, '0500101', '25103', day(500), day(-30), '600'], [C, '0500102', '25203', day(540), day(-20), '900'],
  [C, '0500104', '25402', day(380), day(-90), '300'], [C, '0500108', '25802', day(600), day(-10), '400'],
]);

// ---- monthly targets for the delivery persons (Transport -> Delivery Targets)
const people = await call('GET', '/employees/');
for (const e of (Array.isArray(people.data) ? people.data : []).filter((x) => x.role === 'delivery')) {
  check(`target ${e.first_name}`, await call('PUT', '/performance/targets', {
    employee_id: e.id, month, target_deliveries: 120, target_collections: 100, target_amount: 250000, notes: 'Staging test target',
  }));
}

const cc = await call('GET', '/stock/maintenance/consistency-check');
check(`stock consistency (${cc.data?.issue_count ?? '?'} issues)`, cc.data?.ok ? cc : { status: 500, data: cc.data });
console.log(failed ? `\n${failed} step(s) failed` : '\nStaging data loaded.');
process.exit(failed ? 1 : 0);
