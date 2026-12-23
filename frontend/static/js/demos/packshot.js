/* Generated product pictures for the ordering demo: a package shape per product type, a colour per variant, the
   brand initials and pack size on the label. Generated SVG, so no real product photography or trademarks are used. */
(() => {
  "use strict";
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const PALETTE = ["#2F6B45", "#3B6FD4", "#C2413A", "#D98A2B", "#7A4FB5", "#1E8A8A", "#B4466E", "#5C7A1F", "#8A5A2B", "#2A4D8F"];
  const TINT = { "Home care": ["#E8F0FB", "#F5F8FD"], "Personal care": ["#F7E8F0", "#FCF5F8"], Food: ["#FBEEDC", "#FDF7EE"], Drinks: ["#E4F3EE", "#F3FAF7"] };
  const hash = (s) => { let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const TYPES = [
    [/^(liquid detergent|dishwashing|floor cleaner|fabric softener|cooking oil|sweet soy|chili sauce|tea drink|toilet cleaner)/i, "bottle"],
    [/^(shampoo|conditioner|body wash|hand soap|baby lotion|hair oil)/i, "pump"],
    [/^(glass cleaner|bathroom cleaner|toilet cleaner)/i, "spray"],
    [/^(air freshener|insect spray)/i, "aerosol"],
    [/^mineral water/i, "water"],
    [/^(toothpaste|face wash)/i, "tube"],
    [/^(canned|sweetened condensed)/i, "can"],
    [/^(instant noodles|rice crackers|garbage bags)/i, "pouch"],
    [/^bar soap/i, "bar"],
    [/^deodorant/i, "rollon"],
    [/^(detergent powder|tissue box|tea bags|biscuits|wafer|sanitary pads|instant coffee)/i, "box"],
  ];
  const shape = (name) => (TYPES.find(([re]) => re.test(name)) || [null, "box"])[1];

  function body(kind, c, big, gid) {
    switch (kind) {
      case "bottle": return `<rect x="38" y="14" width="24" height="10" rx="3" fill="#2B2B2B" opacity=".8"/><path d="M34 24h32l6 12v46a8 8 0 0 1-8 8H36a8 8 0 0 1-8-8V36z" fill="${c}"/>${big ? `<path d="M66 30c10 0 12 8 12 14s-4 12-12 12" fill="none" stroke="${c}" stroke-width="5"/>` : ""}`;
      case "pump": return `<rect x="44" y="8" width="18" height="5" rx="2" fill="#333"/><rect x="47" y="12" width="6" height="12" fill="#333"/><rect x="40" y="22" width="20" height="8" rx="3" fill="#444"/><rect x="31" y="29" width="38" height="61" rx="12" fill="${c}"/>`;
      case "spray": return `<path d="M38 12h22l8 6-4 4h-8v8H42v-8z" fill="#333"/><path d="M36 30h28l4 10v42a8 8 0 0 1-8 8H40a8 8 0 0 1-8-8V40z" fill="${c}"/>`;
      case "aerosol": return `<rect x="42" y="8" width="16" height="10" rx="3" fill="#333"/><path d="M36 22q14-8 28 0v62a6 6 0 0 1-6 6H42a6 6 0 0 1-6-6z" fill="${c}"/>`;
      case "water": return `<rect x="42" y="8" width="16" height="8" rx="2" fill="#2A6FD4"/><path d="M40 16h20l6 14v54a6 6 0 0 1-6 6H40a6 6 0 0 1-6-6V30z" fill="#D9ECFB" stroke="#9CC6EE" stroke-width="2"/><rect x="34" y="44" width="32" height="22" fill="${c}"/>`;
      case "tube": return `<path d="M22 58l44-30 12 4 6 10-44 30-12-2z" fill="${c}"/><rect x="78" y="30" width="10" height="12" rx="2" transform="rotate(-34 83 36)" fill="#333"/><path d="M20 56l8 18" stroke="#fff" stroke-width="2" opacity=".6"/>`;
      case "can": return `<ellipse cx="50" cy="34" rx="28" ry="8" fill="#B9BEC2"/><path d="M22 34v32c0 5 12.5 9 28 9s28-4 28-9V34c0 5-12.5 9-28 9s-28-4-28-9z" fill="${c}"/>`;
      case "pouch": return `<path d="M24 18h52l-2 8 4 56a6 6 0 0 1-6 6H28a6 6 0 0 1-6-6l4-56z" fill="${c}"/><path d="M24 26h52" stroke="#fff" stroke-dasharray="3 3" opacity=".6"/>`;
      case "bar": return `<rect x="16" y="36" width="68" height="34" rx="14" fill="${c}"/><rect x="16" y="36" width="68" height="34" rx="14" fill="url(#${gid})"/>`;
      case "rollon": return `<rect x="38" y="10" width="24" height="22" rx="10" fill="#333"/><path d="M36 30h28v54a6 6 0 0 1-6 6H42a6 6 0 0 1-6-6z" fill="${c}"/>`;
      default: return `<path d="M24 26l10-10h46v62l-10 10H24z" fill="${c}" opacity=".75"/><rect x="24" y="26" width="46" height="62" fill="${c}"/><path d="M70 26l10-10v62l-10 10z" fill="#000" opacity=".15"/>`;
    }
  }

  window.SQBPack = (p, size = 120) => {
    const kind = shape(p.name), h = hash(p.name), c = PALETTE[h % PALETTE.length];
    const big = /(1\.5|1\.6|1\.8|2|19) ?L|value pack|50 pcs/i.test(p.name);
    const [t1, t2] = TINT[p.category] || TINT.Food;
    const initials = p.brand.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    const sizeTxt = (p.name.match(/(\d+(?:\.\d+)?\s?(?:x\s?\d+\s?)?(?:ml|L|g|pcs|sheets|bags|pads))/i) || [""])[0];
    const labelY = kind === "bar" ? 56 : kind === "can" ? 58 : kind === "tube" ? 52 : 60;
    const label = kind === "tube" ? "" : `<rect x="34" y="${labelY - 10}" width="32" height="18" rx="4" fill="#fff" opacity=".92"/><text x="50" y="${labelY + 3}" text-anchor="middle" font-family="Manrope, sans-serif" font-size="9" font-weight="800" fill="${c}">${esc(initials)}</text>`;
    return `<svg viewBox="0 0 100 100" width="${size}" height="${size}" role="img" aria-label="${esc(`Illustration: ${p.name}`)}">
      ${kind === "bar" ? `<defs><linearGradient id="gl${h}" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".25"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>` : ""}
      <rect width="100" height="100" rx="14" fill="${t1}"/><circle cx="78" cy="18" r="26" fill="${t2}"/>
      <g>${body(kind, c, big, "gl" + h)}</g>${label}${sizeTxt ? `<text x="50" y="97" text-anchor="middle" font-family="Public Sans, sans-serif" font-size="7" fill="#4B5A52">${esc(sizeTxt)}</text>` : ""}</svg>`;
  };
})();
