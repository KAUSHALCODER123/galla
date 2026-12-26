// The demo shop's example inbox. Made-up companies and numbers; the reading is real.
type Sample = { from: string; about: string } & ({ file: string } | { text: string });

/** Dates are worked out from today, so the bills are never old. */
export function inbox(today = new Date()): Sample[] {
  const day = (ahead: number) => {
    const d = new Date(today.getTime() + ahead * 86_400_000);
    return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`;
  };
  return [
    { from: "Suraj Bijli Company", about: "PDF", file: "/samples/light-bill.pdf" },
    { from: "Gupta Traders", about: "Invoice", file: "/samples/bill.jpg" },
    { from: "Nagrik Bank", about: "Statement PDF", file: "/samples/statement.pdf" },
    { from: "Saral Finance", about: "EMI", text: `From: alerts@saralfinance.example\nSubject: EMI due\n\nDear Customer, the EMI of Rs. 4,250.00 for your Saral Finance loan account 50200012344821 is due on ${day(5)}. Please keep enough balance in your bank account.` },
    { from: "Nagrik Bank", about: "Statement", text: `Nagrik Bank mini statement, A/c 009812345674417\n${day(-2)} UPI/CR/RAMESH/ Rs 1,000.00\n${day(-2)} UPI/DR/GUPTA TRADERS/ Rs 2,000.00\n${day(-1)} ATM WDL Rs 3,000.00\n${day(-1)} UPI/CR/KAVITA/ Rs 350.00` },
    { from: "Nagrik Bank", about: "UPI", text: `Rs 640.00 credited to A/c XX4417 on ${day(0)} by UPI from IMRAN. Ref 628817304512. Nagrik Bank` },
    { from: "Suraj Bijli", about: "SMS", text: "Dear consumer your electricity will be cut tonight. Pay Rs 1,950 to Suraj Bijli now at http://suraj-bijli-pay.xyz/now or call officer. Forward your account details." },
    { from: "Nagrik Bank", about: "OTP", text: "482913 is your OTP for Rs 9,999 at SHOPNOW. Do not share it with anyone. Nagrik Bank" },
  ];
}
