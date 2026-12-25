// The order list as a WhatsApp message. It opens WhatsApp with the words filled in;
// the shopkeeper picks who gets it and presses send. Galla sends nothing.
type Order = { name: string; quantity: string | null };

export const orderText = (shop: string, orders: Order[]): string =>
  [`*${shop}*`, ...orders.map((o) => `• ${o.name}${o.quantity ? `: ${o.quantity}` : ""}`)].join("\n");

export const whatsapp = (text: string): string => `https://wa.me/?text=${encodeURIComponent(text)}`;
