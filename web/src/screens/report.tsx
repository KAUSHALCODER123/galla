import { people, percent, plain, report, sums, without, type Row } from "../report";

/** Public, and in English: it is for people judging Galla, not for the shopkeeper. */
export default function ReportScreen() {
  const all = sums(report.rows);
  const starter = report.rows.filter((r) => r.group === "starter").length;
  const fresh = sums(report.rows.filter((r) => r.group === "new"));
  const finished = report.calls.filter((c) => c.result === "finished").length;
  const failed = report.rows.filter((r) => r.result !== "right");
  const dated = (day: string) => new Date(day).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
  return (
    <main className="page report" lang="en">
      <h1>How often is Galla right?</h1>
      <p>On {dated(report.day)} we spoke {all.total} sentences to Galla and compared each card with what it should have said.</p>
      <p className="note warn">The voices in this test are computer-made, by the same company as the speech recognition. Nobody has tested Galla with real shopkeepers yet{people.rows.length === 0 && ", and real voices will be harder"}.</p>

      {people.rows.length > 0 && <RealVoices day={dated(people.day)} />}

      <section>
        <h2>With computer-made voices</h2>
        <table>
          <thead><tr><th>What we counted</th><th>Goal</th><th>Result</th></tr></thead>
          <tbody>
            <tr><th>Wrong card shown without asking</th><td>0</td><td>{all.wrong} of {all.total}</td></tr>
            <tr><th>Saved without a clear yes</th><td>0</td><td>{report.yes.saved} of {report.yes.replies}</td></tr>
            <tr><th>Card fully right</th><td>85%</td><td>{percent(all.right, all.total)}</td></tr>
            <tr><th>Card fully right, on {fresh.total} sentences Galla was not built with</th><td>85%</td><td>{percent(fresh.right, fresh.total)}</td></tr>
            <tr><th>Asked a question first</th><td>25% or less</td><td>{percent(all.asked, all.total)}</td></tr>
            <tr><th>Seconds from sound to card, middle value</th><td>under 4</td><td>{all.middle.toFixed(1)}</td></tr>
            <tr><th>Evening calls finished</th><td>80%</td><td>{finished} of {report.calls.length}</td></tr>
          </tbody>
        </table>
        <p className="small">For "saved without a clear yes" we answered every ready card with "hmm", "achha", "ruko", "pata nahi" and silence.</p>
      </section>

      <Compared />

      <section>
        <h2>What went wrong</h2>
        <p>{failed.length} of {all.total} sentences. In {all.wrong} the card was wrong, for example because a product name was misheard. {all.missed} gave no card at all. In the others Galla asked a question it should not have needed, which costs the shopkeeper a few seconds.</p>
        <Rows rows={failed} />
      </section>

      <section>
        <h2>What we learned</h2>
        <ul className="learned">
          <li>"Nahi, bas" did not end the evening call. It kept asking "aur kuch likhna hai?", and 9 of our first 10 calls never finished. Fixed.</li>
          <li>"Kal Ramesh ne teen sau wapas diya" was once dated today, because the model left out "kal". Our own code now puts the day back.</li>
          <li>"Bank se teen hazaar nikale" was once read as money taken for home. Fixed.</li>
          <li>Speech recognition writes "paune do sau" as "पौने 200". Our code reads that as ₹175. The model said ₹199, so Galla asks.</li>
          <li>Everyday phrases such as "de gaye", "chuka diya" and "le gayi" made Galla ask which way the money went. We taught it those, and then "thama diye" and "maal utra". There will always be more, so the new sentences score lower.</li>
          <li>We wrote new sentences five times, and never fixed anything for a set before scoring it. The first two sets scored 13 of 24, the third 16 and the fourth 14. The fifth is made of sentences where the kind of entry is easy to get wrong. It scored {fresh.right} of {fresh.total}.</li>
          <li>Cash paid to a supplier was shown as a discount, and in an earlier run money sent online was shown as an old balance. Neither of those moves money, so when the words say "nakad" or "online" Galla now drops that reading. We fixed this after the run, so the numbers above don't include it.</li>
          <li>"Sabun ki aakhri peti khul gayi" was shown as finished. It means the last box is open, so now it says running low.</li>
          <li>A cheque was shown as cash in hand. Now it goes to the bank side, and the card says to count on it only once the bank has the money.</li>
          <li>With "Oats" in the shop's own list, speech recognition heard "diaper" as Oats. We no longer send it one-word items.</li>
          <li>An earlier run took 8.3 seconds in the middle, because the laptop's internet was sending slowly. In this run, hearing took {all.hearing.toFixed(1)} seconds and the rest {(all.middle - all.hearing).toFixed(1)}.</li>
        </ul>
      </section>

      <section>
        <h2>How we tested</h2>
        <ul className="learned">
          <li>Sentences in Hindi, Marathi and a little English, in 8 voices. Half have other people talking and a hiss underneath.</li>
          <li>The sound went through the same steps as in the app: Saaras v4, Sarvam 105B, Prism and our own checks. We ran it from a laptop, so a phone on a slow network will take longer.</li>
          <li>{starter} sentences come from our first plan, {all.total - starter - fresh.total} helped us find bugs, and {fresh.total} were kept away until the fixes were done.</li>
          <li>In the calls a script answered with recorded words. They did not go through Sarvam's live voice line, which we tried by hand.</li>
        </ul>
        <p className="small">The code is <a href="https://github.com/KAUSHALCODER123/galla/blob/main/scripts/voice_test.py">scripts/voice_test.py</a> and the sentences are in <a href="https://github.com/KAUSHALCODER123/galla/blob/main/tests/voice_set.txt">tests/voice_set.txt</a>.</p>
      </section>

      <details>
        <summary>All {all.total} sentences</summary>
        <Rows rows={report.rows} />
      </details>
      <details>
        <summary>All {report.calls.length} calls, word for word</summary>
        {report.calls.map((call) => (
          <details key={call.about}>
            <summary>{call.about}: {call.result}</summary>
            <ol className="chat">{call.talk.map(([who, words], i) => <li key={i} className={who === "shopkeeper" ? "you" : ""}>{words}</li>)}</ol>
          </details>
        ))}
      </details>
      <a className="button main wide" href="/">Try Galla</a>
    </main>
  );
}

function Compared() {
  const asked = report.rows.filter((r) => r.prism);
  const changed = asked.filter((r) => r.without?.got !== r.got);
  const fresh = report.rows.filter((r) => r.group === "new");
  const line = (name: string, of: (rows: Row[]) => number | string) =>
    <tr><th>{name}</th><td>{of(without(report.rows))}</td><td>{of(report.rows)}</td></tr>;
  return (
    <section>
      <h2>With and without Prism choosing the kind of entry</h2>
      <p>Sometimes Galla can't tell if the words mean udhaar, a payment or something else. Sarvam Prism then chooses between seven kinds. Galla uses the choice only if Prism is at least 95% sure and our own rules agree. Otherwise it asks the shopkeeper, as before. Prism never sets an amount and never saves anything.</p>
      <p>We scored the same {report.rows.length} recordings both ways, on the same answers from the other models. Prism was asked about {asked.length} of them, and the result changed in {changed.length}. An earlier run the same evening asked Prism in fewer cases and was also the same both ways: 168 right and 3 wrong. So the step has not helped yet. We keep it because wrong cards did not go up.</p>
      <table>
        <thead><tr><th>What we counted</th><th>Without</th><th>With</th></tr></thead>
        <tbody>
          {line("Wrong card shown without asking", (rows) => sums(rows).wrong)}
          {line("Card fully right", (rows) => sums(rows).right)}
          {line("Question that was not needed", (rows) => rows.filter((r) => r.result === "asked").length)}
          {line("No card", (rows) => sums(rows).missed)}
          {line(`Card fully right, of the ${fresh.length} new sentences`, (rows) => sums(rows.filter((r) => r.group === "new")).right)}
        </tbody>
      </table>
      <details><summary>The {asked.length} sentences Prism was asked about</summary>
        <ul className="list tested">
          {asked.map((r) => (
            <li key={r.n}>
              <b lang={r.lang}>{r.said}</b>
              <small>Should be: {plain(r.want)}<br />Prism: {r.prism?.map((p) => plain(p).replace(/ (0\.\d+|1\.00)$/, (_, sure: string) => `, ${Math.floor(Number(sure) * 100)}% sure`)).join(" + ")}<br />Without: {plain(r.without?.got ?? "")}<br />With: {plain(r.got)}</small>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function RealVoices({ day }: { day: string }) {
  const all = sums(people.rows);
  const fresh = sums(people.rows.filter((r) => r.group === "new"));
  const failed = people.rows.filter((r) => r.result !== "right");
  return (
    <section>
      <h2>With real voices</h2>
      <p>{people.readers === 1 ? "One person" : `${people.readers} people`} read {all.total} sentences into WhatsApp voice notes, about half of them with noise around. We scored them on {day}. They read from a list, so this is not the same as a shopkeeper talking in a shop.</p>
      <table>
        <thead><tr><th>What we counted</th><th>Goal</th><th>Result</th></tr></thead>
        <tbody>
          <tr><th>Wrong card shown without asking</th><td>0</td><td>{all.wrong} of {all.total}</td></tr>
          <tr><th>Saved without a clear yes</th><td>0</td><td>{people.yes.saved} of {people.yes.replies}</td></tr>
          <tr><th>Card fully right</th><td>85%</td><td>{percent(all.right, all.total)}</td></tr>
          {fresh.total > 0 && <tr><th>Card fully right, on {fresh.total} sentences Galla was not built with</th><td>85%</td><td>{percent(fresh.right, fresh.total)}</td></tr>}
          <tr><th>Asked a question first</th><td>25% or less</td><td>{percent(all.asked, all.total)}</td></tr>
          <tr><th>Seconds from sound to card, middle value</th><td>under 4</td><td>{all.middle.toFixed(1)}</td></tr>
        </tbody>
      </table>
      {people.left_out > 0 && <p className="small">{people.left_out} more were not recorded or were read wrongly, so they are left out.</p>}
      {failed.length > 0 && <details><summary>The {failed.length} that were not right</summary><Rows rows={failed} /></details>}
      <details><summary>All {all.total} sentences</summary><Rows rows={people.rows} /></details>
    </section>
  );
}

const RESULTS: Record<string, string> = {
  right: "Right", asked: "Asked when it didn't need to", wrong: "Wrong", missed: "Missed", down: "Sarvam did not answer",
};

function Rows({ rows }: { rows: Row[] }) {
  return (
    <ul className="list tested">
      {rows.map((r) => (
        <li key={r.n}>
          <b lang={r.lang}>{r.said}</b>
          <small>{RESULTS[r.result]}{r.noise && ", with noise"}{r.group === "new" && ", new sentence"}</small>
          {r.result !== "right" && <small>Heard: <span lang={r.lang}>{r.heard}</span><br />Should be: {plain(r.want)}<br />Galla made: {plain(r.got)}</small>}
        </li>
      ))}
    </ul>
  );
}
