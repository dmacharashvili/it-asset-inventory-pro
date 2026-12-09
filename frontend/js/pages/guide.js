// In-app user guide (English + Georgian). Button names go through t() so they always match the UI.
// Sections are shown by role: staff sees only what staff can do.
import { auth } from "../api.js";
import { lang, t } from "../i18n.js";

const ui = s => `<span class="ui">${t(s)}</span>`;
const flow = steps => `<div class="flow">${steps.map(s => `<span>${s}</span>`).join("<i>→</i>")}</div>`;

const SECTIONS = [
  // ------------------------------------------------------------------ everyone
  { id: "start", role: "staff", title: { en: "Getting started", ka: "დაწყება" }, html: {
    en: () => `<ol>
      <li>Sign in with your vlab.ge email and password. A new account gets a temporary password — you must set your own first
        (9+ characters, one uppercase letter, one number, one symbol).</li>
      <li>Switch the language with the 🌐 button in the top bar (or on the sign-in page). The choice is remembered on this device.</li>
      <li>After 15 minutes without activity you are signed out automatically; 5 wrong passwords lock the account for 15 minutes.</li>
      <li>On a phone the menu is at the bottom; ☰ opens the full menu. Tables become cards.</li></ol>`,
    ka: () => `<ol>
      <li>შედით vlab.ge ელფოსტით და პაროლით. ახალ ანგარიშს აქვს დროებითი პაროლი — ჯერ საკუთარი უნდა დააყენოთ
        (მინიმუმ 9 სიმბოლო, ერთი დიდი ასო, ერთი ციფრი, ერთი სპეციალური სიმბოლო).</li>
      <li>ენა შეცვალეთ 🌐 ღილაკით ზედა პანელში (ან შესვლის გვერდზე). არჩევანი ამ მოწყობილობაზე ინახება.</li>
      <li>15 წუთის უმოქმედობის შემდეგ სისტემა ავტომატურად გაგიყვანთ; 5 არასწორი პაროლი ანგარიშს 15 წუთით ბლოკავს.</li>
      <li>ტელეფონზე მენიუ ქვემოთაა; ☰ ხსნის სრულ მენიუს. ცხრილები ბარათებად გარდაიქმნება.</li></ol>` } },

  { id: "concepts", role: "staff", title: { en: "Stock item or asset?", ka: "მარაგი თუ აქტივი?" }, html: {
    en: () => `<ul class="dots">
      <li><b>${t("Stock")}</b> = consumables counted by quantity (toner, cables, mice, paper). One row per product (SKU).
        It changes only by movements: IN, OUT, ADJUSTMENT.</li>
      <li><b>${t("Assets")}</b> = individual devices with a tag and serial number (laptop LAP-0013, monitor, phone).
        One row per physical unit. Each unit has an owner (a person) or is free in stock.</li>
      <li><b>${t("Movements")}</b> = the history of everything. It is written automatically; quantities are never edited.</li></ul>
      <div class="tip">Rule: if you need to know <i>who has it</i> → Asset. If you only need <i>how many are left</i> → Stock.</div>`,
    ka: () => `<ul class="dots">
      <li><b>${t("Stock")}</b> = სახარჯი მასალა, რომელიც რაოდენობით ითვლება (ტონერი, კაბელი, მაუსი, ქაღალდი). თითო პროდუქტს ერთი ჩანაწერი აქვს (SKU).
        იცვლება მხოლოდ მოძრაობით: შემოსვლა, გასვლა, კორექტირება.</li>
      <li><b>${t("Assets")}</b> = ცალკეული მოწყობილობა ტეგითა და სერიული ნომრით (ლეპტოპი LAP-0013, მონიტორი, ტელეფონი).
        თითო ფიზიკურ ერთეულს ერთი ჩანაწერი აქვს. ერთეულს ჰყავს მფლობელი ან თავისუფალია საწყობში.</li>
      <li><b>${t("Movements")}</b> = ყველაფრის ისტორია. იწერება ავტომატურად; რაოდენობა არასოდეს რედაქტირდება.</li></ul>
      <div class="tip">წესი: თუ გჭირდებათ იცოდეთ <i>ვისთანაა</i> → აქტივი. თუ მხოლოდ <i>რამდენი დარჩა</i> → მარაგი.</div>` } },

  { id: "staff", role: "staff", only: "staff", title: { en: "What I can do (staff)", ka: "რისი გაკეთება შემიძლია (თანამშრომელი)" }, html: {
    en: () => `<ul class="dots">
      <li>${ui("Assets")} shows the devices you own. ${ui("Repair / change")} sends a repair or replacement request.</li>
      <li>${ui("Stock")} → ${ui("Request")} asks for consumables. When approved, press ${ui("Take out")} in ${ui("Requests")}.</li>
      <li>${ui("Requests")} → ${ui("New request")} for a new asset, or 🛒 ${ui("Request purchase")} for something not in the warehouse.</li>
      <li>You get a 🔔 notification when your request is approved, rejected or fulfilled.</li></ul>`,
    ka: () => `<ul class="dots">
      <li>${ui("Assets")} აჩვენებს თქვენს მოწყობილობებს. ${ui("Repair / change")} აგზავნის შეკეთების ან შეცვლის მოთხოვნას.</li>
      <li>${ui("Stock")} → ${ui("Request")} — სახარჯი მასალის მოთხოვნა. დამტკიცების შემდეგ ${ui("Requests")}-ში დააჭირეთ ${ui("Take out")}.</li>
      <li>${ui("Requests")} → ${ui("New request")} ახალი აქტივისთვის, ან 🛒 ${ui("Request purchase")} — რაც საწყობში არ არის.</li>
      <li>🔔 შეტყობინება მოგივათ, როცა მოთხოვნა დამტკიცდება, უარყოფილი ან შესრულებული იქნება.</li></ul>` } },

  // ------------------------------------------------------------------ manager
  { id: "stock", role: "manager", title: { en: "Adding stock items — the correct process", ka: "მარაგის დამატება — სწორი პროცესი" }, html: {
    en: () => `<p><b>A) A product that is not in the list yet</b> (only once):</p>
      ${flow([ui("Stock"), `+ ${t("Product")}`, "SKU, unit, levels", t("Initial stock"), t("Save")])}
      <ol><li>${ui("Stock")} → <b>+ ${t("Product")}</b>. Fill name, SKU (product code), category, stock unit (pcs, box …).</li>
      <li>Optional pack: e.g. pack unit <i>box</i>, 10 units per pack → you can later receive whole boxes.</li>
      <li>Set reorder level (warning) and minimum level (critical), supplier and storage location.</li>
      <li><b>${t("Initial stock")}</b> = what is on the shelf now. It is written as the first IN movement.</li></ol>
      <p><b>B) The product already exists → refill, never add it again</b> (SKU must be unique):</p>
      ${flow([ui("Stock"), `⇅ ${t("Move")}`, t("IN — received"), t("Quantity"), t("Register")])}
      <ol><li>Find the product in ${ui("Stock")} and press <b>⇅ ${t("Move")}</b>.</li>
      <li>Type ${ui("IN — received")}, quantity, unit (pcs or box), reason e.g. <i>invoice 123</i> → ${ui("Register")}.</li>
      <li>If you type an existing SKU in + ${t("Product")}, the app offers to refill that product instead.</li></ol>
      <p><b>C) Through the supplier</b> (full process): ${ui("Suppliers")} → ${ui("Purchase orders")} → + ${t("Replenishment order")}
        → ${ui("Send to supplier")} → when goods arrive ${ui("Receive")} (invoice no.) → stock grows automatically.</p>
      <div class="tip">${ui("OUT — issued")} = given out. ${ui("ADJUSTMENT — set exact count")} = after counting the shelf (reason required).
        A wrong movement is fixed with ${ui("Reverse")} in ${ui("Movements")}, not by editing.</div>`,
    ka: () => `<p><b>ა) პროდუქტი, რომელიც სიაში ჯერ არ არის</b> (მხოლოდ ერთხელ):</p>
      ${flow([ui("Stock"), `+ ${t("Product")}`, "SKU, ერთეული, ზღვრები", t("Initial stock"), t("Save")])}
      <ol><li>${ui("Stock")} → <b>+ ${t("Product")}</b>. შეავსეთ დასახელება, SKU (პროდუქტის კოდი), კატეგორია, საზომი ერთეული (ც, ყუთი …).</li>
      <li>შეფუთვა (არასავალდებულო): მაგ. შეფუთვის ერთეული <i>ყუთი</i>, შეფუთვაში 10 ცალი → შემდეგ მთელი ყუთების მიღება შეგიძლიათ.</li>
      <li>მიუთითეთ შეკვეთის ზღვარი (გაფრთხილება) და მინიმალური დონე (კრიტიკული), მომწოდებელი და შენახვის ადგილი.</li>
      <li><b>${t("Initial stock")}</b> = რაც ახლა თაროზეა. იწერება პირველ შემოსვლის მოძრაობად.</li></ol>
      <p><b>ბ) პროდუქტი უკვე არსებობს → შეავსეთ, ხელახლა ნუ დაამატებთ</b> (SKU უნიკალური უნდა იყოს):</p>
      ${flow([ui("Stock"), `⇅ ${t("Move")}`, t("IN — received"), t("Quantity"), t("Register")])}
      <ol><li>იპოვეთ პროდუქტი ${ui("Stock")}-ში და დააჭირეთ <b>⇅ ${t("Move")}</b>.</li>
      <li>ტიპი ${ui("IN — received")}, რაოდენობა, ერთეული (ც ან ყუთი), მიზეზი მაგ. <i>ინვოისი 123</i> → ${ui("Register")}.</li>
      <li>თუ + ${t("Product")}-ში არსებულ SKU-ს აკრეფთ, სისტემა შემოგთავაზებთ ამ პროდუქტის შევსებას.</li></ol>
      <p><b>გ) მომწოდებლის გავლით</b> (სრული პროცესი): ${ui("Suppliers")} → ${ui("Purchase orders")} → + ${t("Replenishment order")}
        → ${ui("Send to supplier")} → საქონლის მოსვლისას ${ui("Receive")} (ინვოისის №) → მარაგი ავტომატურად იზრდება.</p>
      <div class="tip">${ui("OUT — issued")} = გაცემა. ${ui("ADJUSTMENT — set exact count")} = თაროს დათვლის შემდეგ (მიზეზი სავალდებულოა).
        არასწორი მოძრაობა სწორდება ${ui("Reverse")}-ით ${ui("Movements")}-ში და არა რედაქტირებით.</div>` } },

  { id: "assets", role: "manager", title: { en: "Adding assets and assigning them to a user", ka: "აქტივის დამატება და მომხმარებლისთვის გადაცემა" }, html: {
    en: () => `<p><b>1. Register the units</b> (when devices arrive):</p>
      ${flow([ui("Assets"), `+ ${t("Units")}`, t("How many units"), t("Tag prefix (auto numbers)"), t("Create units")])}
      <ol><li>${ui("Assets")} → <b>+ ${t("Units")}</b>. Quantity (e.g. 3), tag prefix (LAP → LAP-0013, LAP-0014 …), model name, category,
        price, warranty end, serial numbers one per line.</li>
      <li>New units are <b>in stock</b> (free) — check them in the ${ui("Summary")} tab.</li></ol>
      <p><b>2. Give a unit to a person</b>:</p>
      ${flow([ui("Assets"), `👤 ${t("Assign")}`, t("New owner"), t("Assign")])}
      <ol><li>Press <b>👤 ${t("Assign")}</b> on a free unit, choose the person. "Move the asset to the new owner's location" sets the location too.</li>
      <li>Status becomes <i>${t("assigned")}</i>; a movement is written automatically.</li></ol>
      <p><b>3. Change the owner</b> (the asset goes to another person) — three ways:</p>
      <ul class="dots"><li>${ui("Assets")} → <b>👤 ${t("Change owner")}</b> on the unit → new owner (empty = back to stock).</li>
      <li>${ui("Assets")} → ${ui("Edit")} → field ${ui("Owner")}.</li>
      <li>${ui("Users")} → <b>💻 ${t("Assets")}</b> on a person → change one unit, or ${ui("Hand over all assets")} (employee leaves or changes role).</li></ul>
      <p><b>Or through a request</b>: the employee sends ${ui("New request")} → manager ${ui("Approve")} → ${ui("Fulfil")} and chooses a free unit — the owner is set automatically.</p>
      <div class="tip">${ui("Move")} changes owner, location and status together (e.g. send to repair: status <i>${t("in repair")}</i>).
        Every change is visible in ${ui("History")} and ${ui("Movements")}.</div>`,
    ka: () => `<p><b>1. ერთეულების რეგისტრაცია</b> (მოწყობილობების მოსვლისას):</p>
      ${flow([ui("Assets"), `+ ${t("Units")}`, t("How many units"), t("Tag prefix (auto numbers)"), t("Create units")])}
      <ol><li>${ui("Assets")} → <b>+ ${t("Units")}</b>. რაოდენობა (მაგ. 3), ტეგის პრეფიქსი (LAP → LAP-0013, LAP-0014 …), მოდელი, კატეგორია,
        ფასი, გარანტიის ვადა, სერიული ნომრები — თითო ხაზზე ერთი.</li>
      <li>ახალი ერთეულები <b>საწყობშია</b> (თავისუფალი) — ნახეთ ჩანართში ${ui("Summary")}.</li></ol>
      <p><b>2. ერთეულის გადაცემა პირისთვის</b>:</p>
      ${flow([ui("Assets"), `👤 ${t("Assign")}`, t("New owner"), t("Assign")])}
      <ol><li>თავისუფალ ერთეულზე დააჭირეთ <b>👤 ${t("Assign")}</b> და აირჩიეთ პირი. მონიშვნა „${t("Move the asset to the new owner's location")}“ ლოკაციასაც ცვლის.</li>
      <li>სტატუსი ხდება <i>${t("assigned")}</i>; მოძრაობა ავტომატურად იწერება.</li></ol>
      <p><b>3. მფლობელის შეცვლა</b> (აქტივი სხვა პირთან გადადის) — სამი გზა:</p>
      <ul class="dots"><li>${ui("Assets")} → ერთეულზე <b>👤 ${t("Change owner")}</b> → ახალი მფლობელი (ცარიელი = საწყობში დაბრუნება).</li>
      <li>${ui("Assets")} → ${ui("Edit")} → ველი ${ui("Owner")}.</li>
      <li>${ui("Users")} → პირზე <b>💻 ${t("Assets")}</b> → ერთი ერთეულის შეცვლა, ან ${ui("Hand over all assets")} (თანამშრომელი მიდის ან როლს იცვლის).</li></ul>
      <p><b>ან მოთხოვნის გზით</b>: თანამშრომელი აგზავნის ${ui("New request")} → მენეჯერი ${ui("Approve")} → ${ui("Fulfil")} და ირჩევს თავისუფალ ერთეულს — მფლობელი ავტომატურად ინიშნება.</p>
      <div class="tip">${ui("Move")} ერთად ცვლის მფლობელს, ლოკაციას და სტატუსს (მაგ. შეკეთებაზე გაგზავნა: სტატუსი <i>${t("in repair")}</i>).
        ყველა ცვლილება ჩანს ${ui("History")}-სა და ${ui("Movements")}-ში.</div>` } },

  { id: "requests", role: "manager", title: { en: "Requests and approvals", ka: "მოთხოვნები და დამტკიცება" }, html: {
    en: () => `${flow([t("pending"), ui("Approve"), t("approved"), ui("Fulfil"), t("fulfilled")])}
      <ul class="dots"><li><b>stock</b>: after approval the employee presses ${ui("Take out")}, or you press ${ui("Fulfil")} — an OUT movement is written.</li>
      <li><b>new asset / custom</b>: ${ui("Fulfil")} → choose a free unit → it is assigned to the requester.</li>
      <li><b>purchase</b>: approve → buy → register the bought unit in ${ui("Assets")} (+ ${t("Units")}) → ${ui("Fulfil")} with that unit.</li>
      <li><b>repair / change</b>: ${ui("Fulfil")} sets the asset status to <i>${t("in repair")}</i>.</li></ul>`,
    ka: () => `${flow([t("pending"), ui("Approve"), t("approved"), ui("Fulfil"), t("fulfilled")])}
      <ul class="dots"><li><b>მარაგი</b>: დამტკიცების შემდეგ თანამშრომელი აჭერს ${ui("Take out")}-ს, ან თქვენ ${ui("Fulfil")}-ს — იწერება გასვლის მოძრაობა.</li>
      <li><b>ახალი / არასტანდარტული აქტივი</b>: ${ui("Fulfil")} → აირჩიეთ თავისუფალი ერთეული → გადაეცემა მომთხოვნს.</li>
      <li><b>შესყიდვა</b>: დამტკიცება → ყიდვა → ნაყიდი ერთეულის რეგისტრაცია ${ui("Assets")}-ში (+ ${t("Units")}) → ${ui("Fulfil")} ამ ერთეულით.</li>
      <li><b>შეკეთება / შეცვლა</b>: ${ui("Fulfil")} აქტივის სტატუსს ცვლის <i>${t("in repair")}</i>-ზე.</li></ul>` } },

  // ------------------------------------------------------------------ admin
  { id: "admin", role: "admin", title: { en: "Users and sign-in sources (admin)", ka: "მომხმარებლები და ავტორიზაციის წყაროები (ადმინი)" }, html: {
    en: () => `<ul class="dots"><li>${ui("Users")} → + ${t("User")}: empty password = a temporary one is generated and shown once.</li>
      <li>⇪ ${t("Import CSV")}: columns email, full_name, role, department, location, password. Use ${ui("Preview only")} first.</li>
      <li>${ui("Identity sources")}: LDAP / Active Directory — ${ui("Test connection")}, ${ui("Preview sync")}, ${ui("Sync now")}.</li>
      <li>Role and Active switches take effect immediately; the user is signed out. ${ui("Audit log")} shows who did what.</li></ul>`,
    ka: () => `<ul class="dots"><li>${ui("Users")} → + ${t("User")}: ცარიელი პაროლი = დროებითი პაროლი გენერირდება და ერთხელ ჩანს.</li>
      <li>⇪ ${t("Import CSV")}: სვეტები email, full_name, role, department, location, password. ჯერ გამოიყენეთ ${ui("Preview only")}.</li>
      <li>${ui("Identity sources")}: LDAP / Active Directory — ${ui("Test connection")}, ${ui("Preview sync")}, ${ui("Sync now")}.</li>
      <li>როლის და აქტიურობის გადამრთველები მაშინვე მოქმედებს; მომხმარებელი გამოდის სისტემიდან. ${ui("Audit log")} აჩვენებს ვინ რა გააკეთა.</li></ul>` } },
];

const LEVEL = { staff: 1, manager: 2, admin: 3 };

export default async function guide(view) {
  const L = lang() === "ka" ? "ka" : "en";
  const my = LEVEL[auth.user?.role] || 1;
  const list = SECTIONS.filter(s => my >= LEVEL[s.role] && (!s.only || s.only === auth.user?.role));
  view.innerHTML = `<div class="guide">
    <nav class="toc">${list.map(s => `<a class="btn sm ghost" href="#/guide/${s.id}">${s.title[L]}</a>`).join("")}</nav>
    ${list.map(s => `<section class="card" id="g-${s.id}"><h3>${s.title[L]}</h3>${s.html[L]()}</section>`).join("")}
  </div>`;
  view.querySelectorAll(".toc a").forEach(a => a.onclick = e => {
    e.preventDefault();
    view.querySelector(`#g-${a.getAttribute("href").split("/").pop()}`)?.scrollIntoView({ behavior: "smooth" });
  });
}
