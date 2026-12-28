<script lang="ts">
  import { cash, microEuro, euroPattern } from "../money";
  const preventDefault = (fn: () => void) => (e: SubmitEvent) => {
    e.preventDefault();
    fn();
  };

  import { telegramCopy } from "../telegram";
  import Discovery from "../Discovery.svelte";
  import {
    titles,
    home,
    labels as languageLabels,
    published,
  } from "../discovery";
  import type { Language } from "../public";
  let { initial }: { initial?: Language } = $props();
  import { cinema } from "../cinema";
  import { edition } from "../edition";
  import { support, publicCopy, pages } from "../public";
  import "../type.css";
  import Stories from "../Stories.svelte";
  import Sheet from "../Sheet.svelte";
  import Flower from "../Flower.svelte";
  import Cafe from "../Cafe.svelte";
  import { onMount, tick } from "svelte";
  import { personal } from "../personal";
  import { sipCopy } from "../sip";
  import { controls } from "../controls";
  import { operator } from "../operator";
  import { copy } from "../catalog";
  import type { components } from "../api";
  type S = components["schemas"];
  const preparing = import.meta.env.VITE_SERVER_PREP === "1";
  const site = import.meta.env.VITE_SERVER_SITE === "1";
  const adminEntry =
    site &&
    typeof location !== "undefined" &&
    location.pathname.replace(/\/$/, "") === "/admin";
  let optionsReady = $state(false);
  let mailConfigured = $state(false);
  let googleConfigured = $state(false);
  let methods = $state<S["Methods"]>();
  let linking = $state(false);
  const setupCopy = {
    ru: [
      "Вход пока не настроен.",
      "Управление",
      "Отправка кодов через Proton SMTP.",
      "Регистрация линии выполняется отдельно.",
      "Способы входа",
      "Подключить Google",
      "Подключить вход по почте",
      "Подключено",
      "Используйте тот же адрес. Сначала войдите по почте, если вы ещё не подключили Google.",
      "Код из письма",
    ],
    it: [
      "Accesso non configurato.",
      "Amministrazione",
      "Invio codici tramite Proton SMTP.",
      "La registrazione della linea è separata.",
      "Metodi di accesso",
      "Collega Google",
      "Collega email",
      "Collegato",
      "Usa lo stesso indirizzo. Se non hai collegato Google, accedi prima via email.",
      "Codice email",
    ],
    en: [
      "Sign-in is not configured.",
      "Administration",
      "Codes are sent via Proton SMTP.",
      "Line registration is separate.",
      "Sign-in methods",
      "Connect Google",
      "Connect email",
      "Connected",
      "Use the same address. Sign in by email first if you have not linked Google.",
      "Email code",
    ],
  };
  const pilotCopy = {
    ru: [
      "Управление выделенной линией",
      "По приглашению",
      "Google",
      "Войти",
      "Только черновики. Исходящие звонки отключены.",
    ],
    it: [
      "Gestisci la linea dedicata",
      "Solo su invito",
      "Google",
      "Accedi",
      "Solo bozze. Chiamate in uscita disattivate.",
    ],
    en: [
      "Manage the dedicated line",
      "Invitation only",
      "Google",
      "Sign in",
      "Drafts only. Outgoing calls are disabled.",
    ],
  };
  const closed = {
    ru: [
      "Приём звонков отключён",
      "Семейный сервис готовится к запуску. Вход пока закрыт.",
    ],
    it: [
      "Chiamate disattivate",
      "Il servizio è in preparazione. Accesso non ancora disponibile.",
    ],
    en: [
      "Calls disabled",
      "The family service is being prepared. Sign-in is closed.",
    ],
  };
  let locale: keyof typeof copy = $derived(initial ?? "ru");
  let film = $derived(cinema[locale]);
  let pilot = $derived(pilotCopy[locale]);
  let words = $derived(setupCopy[locale]);
  let t = $derived(copy[locale]);
  let mailStep = $state(0),
    address = $state(""),
    otp = $state(""),
    retryAt = $state(0),
    clock = $state(0);
  const mailbox = {
    ru: [
      "Войти по email",
      "Адрес почты",
      "Получить код",
      "Если адрес подходит, код придёт на почту. Введите его здесь в течение 5 минут.",
      "Код из письма",
      "Войти",
      "Отправить снова",
      "Назад",
      "Код недействителен или истёк. Проверьте код или запросите новый.",
    ],
    it: [
      "Accedi con email",
      "Indirizzo email",
      "Richiedi codice",
      "Se l’indirizzo è abilitato, riceverai un codice. Inseriscilo qui entro 5 minuti.",
      "Codice ricevuto",
      "Accedi",
      "Invia di nuovo",
      "Indietro",
      "Codice non valido o scaduto. Verifica o richiedine un altro.",
    ],
    en: [
      "Sign in with email",
      "Email address",
      "Send code",
      "If eligible, you will receive a code. Enter it here within 5 minutes.",
      "Email code",
      "Sign in",
      "Resend",
      "Back",
      "Invalid or expired code. Check it or request another.",
    ],
  };
  let mail = $derived(mailbox[locale]);
  import { mandate } from "../mandate";
  const termsCopy = $derived(mandate[locale]);
  function remember(key: string, value: string) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* Storage disabled */
    }
  }
  let loginCycle = 0;
  function sendCode() {
    const cycle = loginCycle;
    run(async () => {
      try {
        await api("auth/email/start", "POST", { email: address, invite });
      } catch (e) {
        if (cycle === loginCycle) throw e;
      }
      if (cycle !== loginCycle) return;
      if (!direct && !loginOpen) return;
      otp = "";
      mailStep = 2;
      clock = Date.now();
      retryAt = clock + 60000;
    });
  }
  $effect(() => {
    if (mailStep !== 2) return;
    const timer = setInterval(() => (clock = Date.now()), 1000);
    return () => clearInterval(timer);
  });
  let connection = $state<S["OAuthPending"]>();
  const oauthText = {
    ru: [
      "Подключение ChatGPT · тестовый клиент",
      "Подключение заменит предыдущий доступ на 24 часа. Отозвать его можно в настройках. Для тестовых звонков нужно отдельное разрешение в настройках.",
      "Разрешить",
      "Отказать",
    ],
    en: [
      "Connect ChatGPT · test client",
      "This replaces your previous grant for 24 hours. Revoke in Settings. Simulated calls require separate permission in Settings.",
      "Allow",
      "Deny",
    ],
    it: [
      "Collega ChatGPT · client di prova",
      "Il nuovo accesso sostituisce quello precedente per 24 ore. Revocalo nelle impostazioni. Le chiamate simulate richiedono un’autorizzazione separata nelle impostazioni.",
      "Consenti",
      "Nega",
    ],
  };
  let authCopy = $derived(oauthText[locale]);
  function decide(allow: boolean) {
    run(async () =>
      location.assign(
        (
          await api("oauth/consent", "POST", {
            ticket: connection?.ticket,
            allow,
            history: allow && oauthHistory,
          })
        ).url,
      ),
    );
  }
  let me: S["Me"] | undefined = $state(),
    line: S["Line"] | undefined = $state(),
    a: S["Assistant"] | undefined = $state(),
    detail: S["Detail"] | undefined = $state();
  let items: S["Call"][] = $state([]);
  let lines: S["Number"][] = $state([]);
  function resetChecks() {
    checkedLine = "";
    reasonByLine = {};
  }
  function transition(line: S["Number"], action: string) {
    if (busy) return;
    const reason = reasonByLine[line.id]?.trim();
    const cancelled = checkedLine === line.id && line.state === "quarantine";
    if (!reason || (action === "available" && !cancelled)) return;
    if (
      !confirm(
        labels.actions[action as keyof typeof labels.actions] +
          " · " +
          line.did +
          "?",
      )
    )
      return;
    resetChecks();
    change("admin/lines/" + line.id + "/transition", {
      state: action,
      ver: line.ver,
      cancelled: action === "available" && cancelled,
      reason,
    });
  }
  const recoveryCopy = {
    en: [
      "Blocked sessions",
      "Confirm remote closure",
      "I verified that this exact provider session ended. Release its capacity and retain the cost hold?",
      "Caller ID · unverified",
    ],
    it: [
      "Sessioni bloccate",
      "Conferma chiusura remota",
      "Ho verificato che questa sessione del provider è terminata. Liberare la capacità mantenendo la riserva di costo?",
      "Numero chiamante · non verificato",
    ],
    ru: [
      "Заблокированные сеансы",
      "Подтвердить завершение у провайдера",
      "Я проверил, что именно этот сеанс у провайдера завершён. Освободить место и сохранить финансовый резерв?",
      "Номер звонящего · не проверен",
    ],
  };
  let blockedSessions: S["BlockedSession"][] = $state([]);
  let health: S["Health"] | undefined = $state(),
    usage: S["Usage"] | undefined = $state(),
    audit: S["Audit"][] = $state([]);
  let members: S["Member"][] = $state([]),
    invites: S["Invitation"][] = $state([]),
    integrations: S["Integration"][] = $state([]);
  let totals = $state<S["Totals"]>(),
    charges = $state<S["Charge"][]>([]),
    chargeId = $state(""),
    provider = $state("openai"),
    reference = $state(""),
    amountText = $state("");
  const amount = $derived(microEuro(amountText));
  let charge = $derived(charges.find((c) => c.id === chargeId));
  const costLabels = {
    ru: [
      "Расходы",
      "Начальный резерв",
      "По счетам",
      "Для лимита",
      "Токены входа и выхода",
      "Звонок",
      "Поставщик",
      "Оператор связи",
      "Код строки счёта",
      "Сумма по счёту, €",
      "Проверить",
      "Записать без возможности отмены",
      "Квитанции",
      "За всё время",
    ],
    en: [
      "Costs",
      "Initial reserve",
      "Invoiced",
      "Budget usage",
      "Input and output tokens",
      "Call",
      "Provider",
      "Carrier",
      "Invoice line ID",
      "Invoice amount, €",
      "Preview",
      "Record permanently",
      "Receipts",
      "All time",
    ],
    it: [
      "Costi",
      "Riserva iniziale",
      "Fatturato",
      "Uso del budget",
      "Token in entrata e uscita",
      "Chiamata",
      "Fornitore",
      "Operatore",
      "ID riga fattura",
      "Importo in fattura, €",
      "Anteprima",
      "Registra definitivamente",
      "Ricevute",
      "Totale storico",
    ],
  };
  let bill = $derived(costLabels[locale]);
  const accountInfo = $derived(
    {
      ru: [
        "Расчёт по использованию",
        "Неполные данные по звонкам",
        "Доступен, пока не подключён",
        "Недоступен",
        "Мои настройки",
        "Нет привязки",
        "Сумма по счетам и расчёт OpenAI показаны отдельно. Резерв используется только для лимита.",
      ],
      en: [
        "Usage estimate",
        "Calls with incomplete usage",
        "Available, not linked",
        "Unavailable",
        "My settings",
        "Not linked",
        "Invoices and OpenAI estimates are shown separately. Reserves count towards the limit only.",
      ],
      it: [
        "Stima dei consumi",
        "Chiamate con dati incompleti",
        "Disponibile, da collegare",
        "Non disponibile",
        "Le mie impostazioni",
        "Non collegato",
        "Fatture e stime OpenAI sono separate. La riserva vale solo per il limite.",
      ],
    }[locale],
  );
  const regLabel = $derived(
    {
      ru: {
        off: "Регистрация выключена",
        registered: "Регистрация подтверждена",
        pending: "Применяем настройки",
        unknown: "Нет подтверждения регистрации",
      },
      en: {
        off: "Registration off",
        registered: "Registered",
        pending: "Applying settings",
        unknown: "Registration unconfirmed",
      },
      it: {
        off: "Registrazione disattivata",
        registered: "Registrazione confermata",
        pending: "Modifica in corso",
        unknown: "Registrazione non confermata",
      },
    }[locale],
  );
  let invoice = $derived({
    id: chargeId,
    provider,
    reference,
    amount,
    currency: "EUR",
  });
  let billPreview = $state<{ request: S["Invoice"]; plan: S["InvoicePlan"] }>();
  let fees = $state<S["LineFee"][]>([]);
  let feeLine = $state(""),
    feePeriod = $state(""),
    feeText = $state(""),
    feeRef = $state("");
  let feePlan = $state<{ request: S["FeeRequest"]; proof: string }>();
  const fee = $derived({
    line: feeLine,
    period: feePeriod,
    reference: feeRef,
    amount: microEuro(feeText),
    currency: "EUR" as const,
  });
  const feeLabels = $derived(
    {
      ru: [
        "Плата за номер",
        "Месяц по выписке",
        "Записывайте один раз за месяц по выписке оператора. Ноль означает подтверждённый бесплатный месяц. Плата учитывается отдельно от звонков.",
        "Всего по выпискам",
        "Месяц или строка уже записаны. Проверьте также дату.",
      ],
      it: [
        "Canone del numero",
        "Mese di fatturazione",
        "Una voce al mese per numero, separata dalle chiamate. Inserisci zero solo se la gratuità è confermata.",
        "Totale registrato",
        "Controlla il mese e le voci già registrate.",
      ],
      en: [
        "Number rental",
        "Statement month",
        "Record one statement entry per number per month, separate from calls. Enter zero only for a confirmed waiver.",
        "Recorded total",
        "Check the date and existing entries for this month or reference.",
      ],
    }[locale],
  );
  function recordFee(apply: boolean) {
    const request = { ...fee };
    const proof = feePlan?.proof;
    if (
      apply &&
      (!proof ||
        JSON.stringify(request) !== JSON.stringify(feePlan?.request) ||
        !confirm(
          [
            t[50],
            lines.find((l) => l.id === feeLine)?.did,
            feePeriod,
            feeRef,
            cash(fee.amount, locale),
          ].join("\n"),
        ))
    )
      return;
    feePlan = undefined;
    run(async () => {
      try {
        if (!apply) {
          const plan = await api("admin/line-fees/preview", "POST", request);
          feePlan = { request, proof: plan.proof };
        } else {
          await api("admin/line-fees", "POST", { ...request, proof });
          feePeriod = feeText = feeRef = "";
          await refresh();
        }
      } catch (e) {
        if (e === 409) {
          error = feeLabels[4];
          return;
        }
        throw e;
      }
    });
  }
  function clearInvoice() {
    reference = "";
    amountText = "";
    billPreview = undefined;
  }
  function reviewInvoice() {
    const request = { ...invoice };
    run(async () => {
      billPreview = {
        request,
        plan: await api("admin/charges/preview", "POST", request),
      };
    });
  }
  function recordInvoice() {
    if (
      !billPreview ||
      JSON.stringify(invoice) !== JSON.stringify(billPreview.request) ||
      !confirm(
        [t[50], chargeId, provider, reference, cash(amount, locale)].join("\n"),
      )
    )
      return;
    const body = { ...billPreview.request, proof: billPreview.plan.proof };
    billPreview = undefined;
    run(async () => {
      await api("admin/charges", "POST", body);
      reference = "";
      amountText = "";
      await refresh();
    });
  }
  import { mailCopy } from "../mail";
  let mc = $derived(mailCopy[locale]);
  let activeMail = $state<S["MailProfile"]>();
  let mailDraft = $state<S["MailDraft"]>({
    provider: "postmark",
    slot: "A",
    sender: "secretary@example.invalid",
    version: 0,
  });
  let checkedMail = $state<{ snapshot: string; proof: string }>();
  let mailOutcome = $state("");
  let vault = $state<S["Slot"][]>([]);
  let credential = $derived(
    vault.find((s) => s.target === "smtp" && s.slot === mailDraft.slot),
  );
  function clearCheck() {
    checkedMail = undefined;
    mailOutcome = "";
  }
  async function loadMail() {
    activeMail = await api("admin/mail");
    if (activeMail) {
      const { provider, slot, sender, version } = activeMail;
      mailDraft = { provider, slot, sender, version };
    }
    checkedMail = undefined;
  }
  function mailAction(action: "rotate" | "check" | "apply" | "test") {
    if (!activeMail || busy) return;
    const request = { ...mailDraft };
    const proof = checkedMail?.proof;
    if (
      action === "apply" &&
      (!proof ||
        checkedMail?.snapshot !== JSON.stringify(request) ||
        !confirm(
          [t[50], request.provider, request.sender, request.slot].join("\n"),
        ))
    )
      return;
    if (action === "rotate" && !confirm(ui.replace)) return;
    if (action === "test" && !confirm(mc.confirm + " " + activeMail.sender))
      return;
    clearCheck();
    run(async () => {
      try {
        if (action === "rotate") {
          await api("admin/vault", "POST", {
            target: "smtp",
            slot: request.slot,
            version: request.version,
            generation: credential?.generation,
          });
          for (let i = 0; i < 16; i++) {
            vault = await api("admin/vault");
            if (credential?.state !== "pending") break;
            await new Promise((resolve) => setTimeout(resolve, 250));
          }
        } else if (action === "check") {
          const plan = await api("admin/mail/check", "POST", request);
          checkedMail = {
            proof: plan.proof,
            snapshot: JSON.stringify(request),
          };
        } else if (action === "apply") {
          await api("admin/mail", "POST", { ...request, proof });
          await loadMail();
        } else {
          mailOutcome = (
            await api("admin/mail/test", "POST", { version: request.version })
          ).outcome;
          await loadMail();
        }
        audit = await api("admin/audit");
      } catch (e) {
        if (e === 409 || e === 422) {
          error = mc.failure;
          return;
        }
        throw e;
      }
    });
  }
  const panels = [
    "access",
    "numbers",
    "integrations",
    "asterisk",
    "mail",
    "charges",
    "audit",
  ] as const;
  let managed = $state(false);
  const managementCopy = {
    ru: [
      "Линии и провайдеры",
      "Управление номерами, ключами SIP и OpenAI, тарифами и историей настроек.",
      "Настроить линии",
      "Номер назначен",
    ],
    it: [
      "Linee e fornitori",
      "Numeri, chiavi SIP e OpenAI, tariffe e cronologia delle impostazioni.",
      "Configura linee",
      "Numero assegnato",
    ],
    en: [
      "Lines and providers",
      "Manage numbers, SIP and OpenAI credentials, rates and configuration history.",
      "Manage lines",
      "Number assigned",
    ],
  };
  let panel = $state<(typeof panels)[number]>("access");
  function selectPanel(section: (typeof panels)[number]) {
    panel = section;
    clearCheck();
    pendingSip = undefined;
    billPreview = undefined;
    if (!site && section === "asterisk") {
      routes = [];
      run(loadSip);
    }
    issued = "";
    resetChecks();
  }
  let quarantine = $derived(
    lines.filter((row) => row.state === "quarantine").length,
  );
  let labels = $derived(operator[locale]);
  const rates = [
    "input",
    "output",
    "context",
    "transcription",
    "summary",
    "fixed",
  ] as const;
  const services = {
    realtime: "OpenAI Realtime",
    responses: "OpenAI Responses",
    google: "Google OIDC",
    telegram: "Telegram",
  };
  let ui = $derived(controls[locale]);
  let sx = $derived(sipCopy[locale]);
  let routes = $state<S["SipStatus"][]>([]);
  let pendingSip = $state<{ plan: S["SipPlan"]; request: S["SipRequest"] }>();
  async function loadSip() {
    pendingSip = undefined;
    routes = await api("admin/sip");
  }
  function reviewSip(row: S["SipStatus"], action: string) {
    pendingSip = undefined;
    run(async () => {
      const request = {
        line: row.line,
        epoch: row.epoch,
        version: row.draft,
        action,
      };
      const plan = await api("admin/sip/preview", "POST", request);
      pendingSip = { request, plan };
    });
  }
  function commitSip(row: S["SipStatus"], retry = false) {
    const proposal = pendingSip;
    pendingSip = undefined;
    run(async () => {
      if (retry)
        await api("admin/sip/reconcile", "POST", {
          line: row.line,
          epoch: row.epoch,
        });
      else if (proposal && proposal.request.line === row.line)
        await api("admin/sip", "POST", {
          ...proposal.request,
          proof: proposal.plan.proof,
        });
      else return;
      for (let i = 0; i < 16; i++) {
        await new Promise((resolve) => setTimeout(resolve, 400));
        await loadSip();
        if (routes.find((r) => r.line === row.line)?.outcome !== "pending")
          break;
      }
      await refresh();
    });
  }
  let configs = $state<S["Profile"][]>([]);
  let draft = $state<S["Profile"]>({
    target: "realtime",
    version: 0,
    slot: "A",
  });
  let saved = $state(false);
  let preview = $state<S["Preview"]>();
  let snapshot = $state("");
  let current = $derived(configs.find((c) => c.target === draft.target));
  let selected = $derived(
    vault.find((s) => s.target === draft.target && s.slot === draft.slot),
  );
  function rotate() {
    if (!selected || !confirm(ui.replace)) return;
    const { target, slot, generation } = selected;
    const version = draft.version;
    preview = undefined;
    saved = false;
    run(async () => {
      await api("admin/vault", "POST", { target, slot, generation, version });
      for (let i = 0; i < 12; i++) {
        vault = await api("admin/vault");
        if (
          vault.find((s) => s.target === target && s.slot === slot)?.state !==
          "pending"
        )
          break;
        await new Promise((resolve) => setTimeout(resolve, 300));
      }
    });
  }
  function editProfile(target: string) {
    saved = false;
    preview = undefined;
    draft = {
      ...(configs.find((c) => c.target === target) ?? {
        target,
        version: 0,
        ...(target === "tariff"
          ? {
              input: 3,
              output: 8,
              context: 2,
              transcription: 4,
              summary: 5,
              fixed: 1,
            }
          : target.startsWith("sip-")
            ? {
                slot: "A",
                host: "sip.example.invalid",
                port: 5070,
                transport: "udp",
                account: "",
              }
            : { slot: "A" }),
      }),
    };
  }
  function reviewProfile() {
    run(async () => {
      preview = undefined;
      saved = false;
      snapshot = JSON.stringify(draft);
      preview = await api("admin/config/preview", "POST", draft);
    });
  }
  function saveProfile() {
    if (!preview || snapshot !== JSON.stringify(draft) || !confirm(ui.confirm))
      return;
    const body = { ...draft, proof: preview.proof };
    preview = undefined;
    run(async () => {
      await api("admin/config", "POST", body);
      await refresh();
      saved = true;
    });
  }
  let ai = $derived(personal[locale]);
  let optionalLine = $state(false);
  let sharedLine = $state(false);
  let coverage = $derived(
    {
      ru: [
        "Без личного номера. Переадресацию можно подключить позже.",
        "Общая линия для исходящих. Обратные звонки недоступны.",
        "Запросить номер для переадресации",
      ],
      it: [
        "Senza numero personale. Puoi attivare il trasferimento in seguito.",
        "Linea condivisa in uscita. Non può ricevere richiamate.",
        "Richiedi un numero per il trasferimento",
      ],
      en: [
        "No personal number. You can enable forwarding later.",
        "Shared outbound line. Callbacks are unavailable.",
        "Request a forwarding number",
      ],
    }[locale],
  );
  let sponsored = $derived(
    {
      ru: "Внутренний тариф · €0 в месяц, бессрочно. Действуют технические лимиты.",
      en: "Internal plan · €0 per month, no end date. Safety limits apply.",
      it: "Piano interno · 0 € al mese, senza scadenza. Si applicano limiti tecnici.",
    }[locale],
  );
  let historyAccess = $state(false),
    oauthHistory = $state(false);
  let consent = $state(false),
    accessKey = $state("");
  let permissions = $state<S["Permission"][]>([]);
  let policy: S["Delegation"] | undefined = $state();
  let delegated = $state(false),
    destinations = $state<S["DelegationEdit"]["countries"]>([]),
    maxCalls = $state(3),
    maxCost = $state(0.01);
  const regions = {
    IT: "+39 02 · 06",
    CH: "+41 22 · 44 · 91",
    FR: "+33 1–5",
    DE: "+49 30 · 40 · 89",
    CA: "+1 514 / 416 555 01xx",
  };
  const regionNames = $derived(
    new Intl.DisplayNames([locale], { type: "region" }),
  );
  function editDelegation(value?: S["Delegation"]) {
    policy = value;
    permissions = value?.permissions.length
      ? value.permissions.map((p) => ({ ...p }))
      : [{ number: "", question: "" }];
    delegated = value?.enabled ?? false;
    destinations = [...(value?.countries ?? [])];
    maxCalls = value?.daily_calls ?? 3;
    maxCost = (value?.daily_micro_eur ?? 10000) / 1000000;
  }
  function saveDelegation() {
    if (!policy || busy) return;
    const body: S["DelegationEdit"] = {
      ...(!delegated ? { generation: policy.generation } : {}),
      permissions: delegated
        ? permissions.map(({ number, question, booking }) => ({
            ...(booking ? { booking: true } : {}),
            number,
            question: question.trim(),
          }))
        : [],
      revision: policy.revision,
      enabled: delegated,
      countries: delegated ? destinations : [],
      daily_calls: delegated ? maxCalls : policy.daily_calls,
      daily_micro_eur: delegated
        ? Math.round(maxCost * 1000000)
        : policy.daily_micro_eur,
    };
    run(async () => {
      try {
        editDelegation(await api("mcp/delegation", "POST", body));
      } catch (e) {
        if (e === 422) {
          error = ai.invalid;
          return;
        }
        throw e;
      }
    });
  }
  let grant: S["Grant"] | undefined = $state(),
    tasks: S["Task"][] = $state([]);
  const ed = $derived(edition[locale]);
  let olderTasks = $state(false);
  function showTasks(rows: S["Task"][]) {
    tasks = rows;
    olderTasks = rows.length === 30;
  }
  async function loadOlder() {
    const older: S["Task"][] = await api(
      "tasks",
      "GET",
      undefined,
      tasks.at(-1)?.id,
    );
    tasks = [...tasks, ...older];
    olderTasks = older.length === 30;
  }
  let filter = $state("all");
  let question = $state("");
  let destination = $state(site ? "" : "700");
  let draftKey = "";
  let booking = $state(false),
    sourceTask = $state("");
  function attention(t: S["Task"]) {
    return (
      t.state === "partial" ||
      t.state === "unknown" ||
      (t.state === "completed" && t.booking && t.resolution !== "confirmed")
    );
  }
  const unresolved = $derived(tasks.filter(attention));
  function resume(t: S["Task"]) {
    if (busy || question.trim() || !attention(t)) return;
    sourceTask = t.id;
    sourceCall = destination = draftKey = "";
    booking = false;
    question = t.title;
    document
      .querySelector<HTMLInputElement>("form.compose input[type=tel]")
      ?.focus();
  }
  let sourceCall = $state(""),
    sourceDate = $state("");
  const followCopy = {
    ru: [
      "Задать вопрос по звонку",
      "Исходное сообщение",
      "Отвязать",
      "Ответ неполный. Проверьте, что осталось неясным.",
    ],
    it: [
      "Fai una domanda sulla chiamata",
      "Messaggio originale",
      "Scollega",
      "Risposta parziale. Verifica cosa resta da chiarire.",
    ],
    en: [
      "Ask a follow-up question",
      "Original message",
      "Unlink",
      "Partial reply. Check what remains unresolved.",
    ],
  };
  let follow = $derived(followCopy[locale]);
  function beginFollowUp() {
    if (!detail || question.trim() || busy) return;
    booking = false;
    sourceTask = "";
    sourceCall = detail.id;
    sourceDate = detail.started;
    destination = question = draftKey = "";
    navigate(15);
  }
  function saveQuestion() {
    const title = question.trim();
    if (!title || busy) return;
    draftKey ||= crypto.randomUUID();
    run(async () => {
      await api("tasks", "POST", {
        title,
        destination,
        idempotency_key: draftKey,
        ...(booking ? { booking: true } : {}),
        ...(sourceTask ? { source_task: sourceTask } : {}),
        ...(sourceCall ? { source_call: sourceCall } : {}),
      });
      booking = false;
      sourceTask = sourceCall = question = draftKey = "";
      destination = site ? "" : "700";
      filter = "all";
      showTasks(await api("tasks"));
    });
  }
  function approveTask(task: S["Task"]) {
    if (
      !task.booking &&
      !confirm(ai.approve + "\n" + task.destination + "\n\n" + task.title)
    )
      return;
    filter = "all";
    change("tasks/" + task.id + "/confirm", {
      version: task.version,
      destination: task.destination,
      ...(task.booking ? { booking: true } : {}),
    });
  }
  $effect(() => {
    if (
      page !== 15 ||
      busy ||
      error ||
      !me?.workspace ||
      !tasks.some(
        (t) =>
          t.state === "calling" || (t.state === "draft" && t.chat_required),
      )
    )
      return;
    // Background reads must neither disable inputs nor replace a newer action.
    let stopped = false;
    const timer = setTimeout(async () => {
      try {
        const updated: S["Task"][] = await api("tasks");
        if (stopped) return;
        // A changed first page invalidates the cursor chain.
        if (
          tasks.length <= 30 ||
          updated.length !== 30 ||
          updated[29].id !== tasks[29].id
        )
          showTasks(updated);
        else tasks = [...updated, ...tasks.slice(30)];
      } catch (e) {
        if (!stopped)
          run(async () => {
            throw e;
          });
      }
    }, 2000);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  });
  let ticket: HTMLDialogElement;
  const shown = $derived(
    tasks.filter(
      (task) =>
        filter === "all" ||
        (filter === "attention"
          ? attention(task)
          : task.state === filter && !attention(task)),
    ),
  );
  function outcome(value: string) {
    const statuses: Record<string, string> = {
      complete: ed.complete,
      partial: ed.partial,
      active: ed.active,
      failed: ed.failed,
      empty: ed.empty,
    };
    return Object.hasOwn(statuses, value) ? statuses[value] : value;
  }
  let account = $state<HTMLElement>();
  let searching = $state(false);
  async function toggleSearch() {
    searching = !searching;
    if (searching) {
      detail = undefined;
      await tick();
      document.querySelector<HTMLInputElement>(".inbox input")?.focus();
    } else {
      query = "";
      await run(refresh);
    }
  }
  const drafts = $derived(tasks.filter((task) => task.state === "draft"));
  function navigate(next: number) {
    account?.hidePopover?.();
    if (site && next === 14 && !adminEntry) {
      location.assign("/admin");
      return;
    }
    accessKey = "";
    consent = false;
    historyAccess = false;
    oauthHistory = false;
    detail = undefined;
    filter = "all";
    resetChecks();
    page = next;
    window.scrollTo(0, 0);
  }
  let page = $state(12),
    busy = $state(true),
    error = $state(""),
    invite = $state(""),
    code = $state(""),
    link = $state(""),
    internal = $state(false),
    email = $state(""),
    issued = $state(""),
    issuedId = $state(""),
    query = $state(""),
    did = $state(""),
    ingress = $state(""),
    secret_ref = $state("");
  const loginEntry =
    typeof location !== "undefined" &&
    location.pathname.replace(/\/$/, "") === "/login";
  const direct = adminEntry || loginEntry;
  let storageNotice = $state(published && !direct);
  let loginOpen = $state(false);
  function dismissLogin() {
    loginCycle++;
    loginOpen = false;
    otp = invite = address = error = "";
    mailStep = 0;
  }
  function showLogin(e: MouseEvent) {
    if (direct || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (!busy) optionsReady = false;
    loginOpen = true;
    if (site && !busy) run(refresh);
  }
  let info = $derived(publicCopy[locale]);
  let full = $state(false);
  let tg = $derived(telegramCopy[locale]);
  let botState = $state<{
    available: boolean;
    pending?: boolean;
    same?: boolean;
    current?: boolean;
    linked?: boolean;
    full?: boolean;
    delivery?: string;
  }>();
  let botCode = $state(""),
    botUrl = $state(""),
    botError = $state(""),
    botNotice = $state("");
  async function reloadBot() {
    botState = await api("telegram/status");
    if (!botState?.pending) {
      botCode = botUrl = "";
      full = false;
    }
  }
  async function configureBot(
    action: "pair" | "confirm" | "disconnect" | "test",
  ) {
    botError = botNotice = "";
    await run(async () => {
      try {
        if (action === "pair") {
          full = false;
          botUrl = (await api("telegram/link", "POST")).url;
        } else if (action === "disconnect")
          await api("telegram/link", "DELETE");
        else if (action === "confirm")
          await api("telegram/confirm", "POST", { code: botCode, full });
        else {
          const state = (await api("telegram/test", "POST")).state;
          botNotice =
            state === "sent"
              ? tg.sent
              : state === "unknown"
                ? tg.unknown
                : tg.blocked;
        }
        await reloadBot();
      } catch (e) {
        if (e === 401) throw e;
        botError =
          e === 429
            ? tg.limited
            : action === "confirm" && e === 409
              ? tg.wrong
              : tg.unavailable;
        await reloadBot().catch(() => {});
      }
    });
  }
  let checkedLine = $state("");
  let reasonByLine = $state<Record<string, string>>({});
  const languages = ["it", "ru", "en"];
  async function api(
    path: string,
    method = "GET",
    body?: unknown,
    cursor = "",
  ) {
    const r = await fetch("/api/v1/" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-CSRF": "1",
        "Idempotency-Key": crypto.randomUUID(),
        "X-Cursor": cursor,
        "X-Search":
          path === "calls" || path === "export"
            ? encodeURIComponent(query)
            : "",
      },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw r.status;
    return r.json();
  }
  async function run(fn: () => Promise<unknown>) {
    busy = true;
    error = "";
    try {
      await fn();
    } catch (e) {
      if (e === 401) {
        me = undefined;
        methods = undefined;
        if (site) {
          location.replace("/");
          return;
        }
        editDelegation();
        grant = connection = line = a = undefined;
        audit = [];
        lines = [];
        charges = [];
        integrations = [];
        fees = [];
        feePlan = undefined;
        feeLine = feePeriod = feeText = feeRef = "";
        accessKey = issued = link = code = "";
        query = "";
        searching = false;
        tasks = [];
        booking = false;
        sourceTask = sourceCall = question = draftKey = "";
        destination = site ? "" : "700";
        members = [];
        invites = [];
        items = [];
        detail = undefined;
      }
      error =
        e === 403 && mailStep === 2
          ? mail[8]
          : t[
              e === 403
                ? 40
                : e === 409
                  ? 41
                  : e === 429
                    ? 43
                    : e instanceof TypeError
                      ? 42
                      : 48
            ];
    } finally {
      busy = false;
    }
  }
  async function readLetter(id: string) {
    if (busy) return;
    await run(async () => {
      const selected = await api("calls/" + id);
      if (page !== 12 || !me?.workspace) return;
      detail = selected;
      await tick();
      document.querySelector<HTMLElement>(".letter h2")?.focus();
    });
  }
  let inboxFailed = $state(false),
    callsReady = $state(false);
  async function refresh() {
    resetChecks();
    me = await api("me").catch((e) => {
      if (e !== 401) throw e;
    });
    if (me && published && !direct && preferred) {
      locale = preferred;
      document.documentElement.lang = locale;
      preferred = undefined;
    }
    if (me && loginOpen) dismissLogin();
    if (loginEntry && me) {
      location.replace("/");
      return;
    }
    if (site && (me || direct || loginOpen)) {
      const options = await api("auth/options");
      mailConfigured = options.email;
      googleConfigured = options.google;
      optionsReady = true;
      methods = me?.workspace ? await api("auth/methods") : undefined;
      if (adminEntry && me?.admin && !health) page = 14;
      if (adminEntry && me?.workspace && !me.admin) location.replace("/");
    }
    if (me?.workspace) {
      if (site)
        await reloadBot().catch(() => {
          botState = { available: false };
        });
      totals = await api("costs");
      if (!site) {
        connection = await api("oauth/request");
        grant = await api("mcp");
        const current: S["Delegation"] | undefined = grant?.active
          ? await api("mcp/delegation")
          : undefined;
        if (!current || current.revision !== policy?.revision)
          editDelegation(current);
        else policy = current;
        if (!grant?.active) accessKey = "";
      }
      showTasks(await api("tasks"));
      line = await api("line").catch((e) => {
        if (e !== 404) throw e;
      });
      a = await api("assistant");
      try {
        detail = undefined;
        items = await api("calls");
        inboxFailed = false;
        callsReady = true;
      } catch (e) {
        items = [];
        detail = undefined;
        callsReady = false;
        inboxFailed = true;
        if (e === 401) throw e;
      }
    }
    if (me?.admin && (!site || adminEntry)) {
      if (!me.workspace) page = 14;
      members = await api("admin/members");
      invites = await api("admin/invitations");
      if (site) managed = Array.isArray((await api("admin/pilot")).routes);
      integrations = await api("admin/integrations");
      configs = await api("admin/config");
      vault = await api("admin/vault");
      await loadMail();
      editProfile(
        managed && !["google", "telegram"].includes(draft.target)
          ? "google"
          : draft.target,
      );
      if (!invites.some((item) => item.id === issuedId)) issued = "";
      lines = await api("admin/lines");
      health = await api("admin/health");
      blockedSessions = await api("admin/blocked-sessions");
      charges = await api("admin/charges");
      if (managed) {
        fees = await api("admin/line-fees");
        if (!lines.some((l) => l.id === feeLine)) feeLine = lines[0]?.id ?? "";
      }
      if (!charges.some((c) => c.id === chargeId)) {
        clearInvoice();
        chargeId = charges[0]?.id ?? "";
      }
      usage = await api("admin/usage");
      audit = await api("admin/audit");
    }
  }
  function change(
    path: string,
    body: unknown = {},
    method = "POST",
    ask = false,
  ) {
    if (
      ask &&
      !confirm(
        path === "line/disconnect"
          ? ed.disconnect
          : path.startsWith("tasks/")
            ? ed.cancel
            : t[50],
      )
    )
      return;
    run(async () => {
      try {
        await api(path, method, body);
      } finally {
        // A restriction can commit before the independent receipt fails.
        code = link = "";
        detail = undefined;
        await refresh();
      }
    });
  }
  function date(s: string) {
    return new Date(s).toLocaleString(locale, {
      timeZone: "Europe/Rome",
      dateStyle: "medium",
      timeStyle: page === 14 ? "medium" : "short",
    });
  }
  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(items)], { type: "application/json" }),
    );
    const el = document.createElement("a");
    el.href = url;
    el.download = "messages.json";
    el.click();
    URL.revokeObjectURL(url);
  }
  let preferred: Language | undefined;
  onMount(() => {
    let saved;
    try {
      saved = localStorage.getItem("locale");
      storageNotice = !localStorage.getItem("notice-v1");
    } catch {
      storageNotice = true;
    }
    if (saved === "en" || saved === "it" || saved === "ru") {
      if (!published || direct) locale = saved;
      else preferred = saved;
    }
    document.documentElement.lang = locale;
    if (!preparing) run(refresh);
  });
</script>

{#if published && !me && !direct}
  <Discovery
    lang={locale}
    title={titles[locale]}
    description={film.lead + " " + info.free + "."}
  />
{/if}
<svelte:head
  >{#if !published || me || direct}<title
      >{direct && !me ? info.login + " · " : ""}hellofor.me</title
    ><meta name="robots" content="noindex" />{/if}</svelte:head
>
{#snippet expenses(c: Omit<S["Totals"], "internal" | "line_optional">)}
  {#if c.live_usd != null || c.astra_usd != null}
    <p data-estimate>
      <strong
        >OpenAI · {accountInfo[0]}{#if !c.unpriced}
          · {cash(
            (c.live_usd ?? 0) + (c.astra_usd ?? 0),
            locale,
            "USD",
          )}{/if}</strong
      >
      <br />Live · {c.live_usd == null ? "—" : cash(c.live_usd, locale, "USD")} ·
      Astra · {c.astra_usd == null ? "—" : cash(c.astra_usd, locale, "USD")}
    </p>
  {/if}
  {#if c.unpriced}<p data-incomplete>{accountInfo[1]} · {c.unpriced}</p>{/if}
  <p>
    {bill[2]} · {c.invoiced ? cash(c.invoiced, locale) : "—"}<br />OpenAI · {c.openai
      ? cash(c.openai, locale)
      : "—"} · {bill[7]} · {c.carrier ? cash(c.carrier, locale) : "—"}
  </p>
  <small
    >{bill[1]} · {cash(c.reserved_eur, locale)} · {bill[3]} · {cash(
      c.budget,
      locale,
    )}<br />
    {bill[12]} · {c.receipts} · {bill[4]} · {c.input} / {c.output}
    {#if c.active_ms != null}
      · Live {c.active_ms / 1000} s{/if}</small
  >
{/snippet}

{#snippet mast(title: string, kicker: string)}
  <div class="mast">
    <div>
      {#if preparing || me?.pending || connection?.pending}<small
          >{kicker}</small
        >{/if}
      <h1>{title}</h1>
    </div>
    {#if page === 12 && me?.workspace && !me.pending}
      <button class="add-task" onclick={() => navigate(15)}
        >+ {film.newTask}</button
      >
    {/if}
  </div>
{/snippet}
{#snippet status()}
  <div role="status" hidden={!busy && !error}>
    {busy ? t[46] : error}
    {#if error}<button onclick={() => run(refresh)}>{t[39]}</button>{/if}
  </div>
{/snippet}
{#snippet signIn()}
  <article id="sign-in" tabindex="-1">
    <small>{adminEntry ? setupCopy[locale][1] : pilot[1]}</small>
    <h1>{info.login}</h1>
    {#if site && googleConfigured && mailConfigured && adminEntry}<p>
        {film.email}
      </p>{/if}
    {#if site && !optionsReady}
      <!-- Loading and network failures are announced in the page status. -->
    {:else if site && !mailConfigured && !googleConfigured}
      <p>{setupCopy[locale][0]}</p>
    {:else}
      <form
        onsubmit={preventDefault(() =>
          run(async () => {
            if (mailStep) return;
            if (site && !googleConfigured) {
              mailStep = 1;
              return;
            }
            location.assign((await api("auth/start", "POST", { invite })).url);
          }),
        )}
      >
        {#if site}
          <details class="invitation" open={!!invite}>
            <summary>{film.invite}</summary>
            <label
              >{t[3]}<input
                type="password"
                autocomplete="off"
                bind:value={invite}
              /></label
            >
            <p>{film.first}</p>
          </details>
        {:else}
          <label
            >{t[3]}<input
              type="password"
              autocomplete="off"
              bind:value={invite}
            /></label
          >
        {/if}
        {#if !site}<p>{t[5]}</p>{/if}
        {#if (!site || googleConfigured) && !mailStep}<button disabled={busy}
            >{#if site}<svg width="20" height="20" viewBox="0 0 24 24"
                ><path
                  fill="#4285F4"
                  d="M22.6 12.2c0-.8-.1-1.6-.2-2.2H12v4.3h6a5.2 5.2 0 0 1-2.2 3.3v2.8h3.6c2.1-1.9 3.2-4.8 3.2-8.2"
                /><path
                  fill="#34A853"
                  d="M12 23c3 0 5.5-1 7.4-2.6l-3.6-2.8c-1 .7-2.3 1.1-3.8 1.1-2.9 0-5.3-1.9-6.2-4.5H2.1V17A11 11 0 0 0 12 23"
                /><path
                  fill="#FBBC05"
                  d="M5.8 14.2a6.7 6.7 0 0 1 0-4.4V7H2.1a11 11 0 0 0 0 10Z"
                /><path
                  fill="#EA4335"
                  d="M12 5.3c1.7 0 3.1.6 4.3 1.7l3.2-3.1A11 11 0 0 0 2.1 7l3.7 2.8A6.6 6.6 0 0 1 12 5.3"
                /></svg
              >
              {info.google}{:else}{t[4]} →{/if}</button
          >{/if}
      </form>
      {#if !mailStep}
        {#if !site || mailConfigured}<p>
            <button
              class="light"
              data-email="open"
              onclick={() => (mailStep = 1)}
              >{site ? info.mail : mail[0]}</button
            >
          </p>{/if}
      {:else}
        <form
          onsubmit={preventDefault(() => {
            if (mailStep === 1) {
              sendCode();
              return;
            }
            run(async () => {
              await api("auth/email/verify", "POST", { code: otp });
              otp = invite = address = "";
              mailStep = 0;
              await refresh();
            });
          })}
        >
          {#if mailStep === 1}
            <label
              >{mail[1]}<input
                data-email="address"
                type="email"
                required
                autocomplete="email"
                bind:value={address}
              /></label
            >
            <button data-email="start" disabled={busy}>{mail[2]}</button>
          {:else}
            <p>{mail[3]}</p>
            <label
              >{mail[4]}<input
                data-email="code"
                inputmode="numeric"
                autocomplete="one-time-code"
                maxlength="6"
                pattern={"[0-9]{6}"}
                required
                bind:value={otp}
              /></label
            >
            <button data-email="verify" disabled={busy}>{mail[5]}</button>
            <button
              type="button"
              class="light"
              disabled={busy || clock < retryAt}
              onclick={sendCode}
              >{mail[6]}
              {clock < retryAt
                ? Math.ceil((retryAt - clock) / 1000)
                : ""}</button
            >
          {/if}
          <p>
            <button
              type="button"
              class="light"
              onclick={() => {
                mailStep--;
                otp = error = "";
              }}>{mail[7]}</button
            >
          </p>
        </form>
      {/if}
    {/if}
  </article>{/snippet}
{#if storageNotice && !me}
  <aside data-storage>
    {termsCopy.notice}
    <a data-sveltekit-reload href="/{locale}/cookies.html">{termsCopy.more}</a>
    <button
      class="light"
      onclick={() => {
        storageNotice = false;
        remember("notice-v1", "1");
      }}>{termsCopy.ok}</button
    >
  </aside>
{/if}
<header class={{ overlay: !direct && !me && !preparing }}>
  <strong class="brand"><Flower />hellofor.me</strong>
  {#if !me && !preparing}<a
      data-sveltekit-reload
      onclick={showLogin}
      href={direct ? "/" : "/login"}>{direct ? info.home : info.login}</a
    >{/if}
  <select
    aria-label="Language"
    bind:value={locale}
    onchange={(e) => {
      remember("locale", e.currentTarget.value);
      preferred = undefined;
      document.documentElement.lang = e.currentTarget.value;
      if (published && !me && !direct && !loginOpen)
        location.assign(home(e.currentTarget.value as Language));
    }}
    ><option value="ru">RU</option><option value="it">IT</option><option
      value="en">EN</option
    ></select
  >
  {#if me}
    <button
      class="account"
      popovertarget="account-panel"
      aria-label={ed.private}
    >
      <svg
        width="22"
        height="22"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
        aria-hidden="true"
        ><circle cx="12" cy="8" r="4" /><path d="M4 21a8 7 0 0 1 16 0" /></svg
      >
    </button>
    <div popover="auto" id="account-panel" bind:this={account}>
      {#if !me.pending && !connection?.pending}
        {#each [13, 14] as n}
          {#if n === 14 ? me.admin : me.workspace}
            <button
              data-page={n}
              aria-pressed={page === n}
              onclick={() => navigate(n)}>{t[n]}</button
            >
          {/if}{/each}
      {/if}
      <button
        data-logout
        class="light"
        onclick={() =>
          run(async () => {
            await api("logout", "POST");
            location.replace("/");
          })}>{t[15]}</button
      >
    </div>{/if}
</header>
<main
  class={{
    operator: me?.admin && page === 14,
    landing: !me && !preparing && !direct,
  }}
>
  {#if !loginOpen || me}{@render status()}{/if}
  {#if preparing}
    <section>
      {@render mast(closed[locale][0], "hellofor.me")}
      <p>{closed[locale][1]}</p>
    </section>
  {:else if !me}
    {#if direct}<div class="direct">{@render signIn()}</div>
    {:else}
      <div class="hero">
        <Cafe {locale} badge={published ? "" : ai.sandbox} close={ed.close} />
        <Stories {locale} close={ed.close} />
      </div>
      {#if loginOpen}<Sheet
          title={info.login}
          close={ed.close}
          dismiss={dismissLogin}
        >
          {@render status()}{@render signIn()}
        </Sheet>{/if}
    {/if}
  {:else if me.workspace && connection?.pending}
    <article>
      {@render mast(authCopy[0], ed.private)}
      <strong>{connection.client}</strong>
      {#if line}<p>{line.did}</p>{/if}
      <p>{ai.scope} {authCopy[1]}</p>
      <label
        ><input
          data-oauth="history"
          type="checkbox"
          bind:checked={oauthHistory}
        />{ai.history}</label
      >
      <div class="setting">
        <button data-oauth="allow" disabled={busy} onclick={() => decide(true)}
          >{authCopy[2]}</button
        ><button
          data-oauth="deny"
          class="light"
          disabled={busy}
          onclick={() => decide(false)}>{authCopy[3]}</button
        >
      </div>
    </article>
  {:else if me.pending}{@render mast(t[2], ed.setup)}
    <button onclick={() => change("enrollment/claim")}>{t[6]}</button>
  {:else}
    <nav class="primary" aria-label={page === 14 ? ed.admin : ed.private}>
      {#each [12, 15] as n}
        {#if me.workspace}
          <button
            data-page={n}
            aria-pressed={page === n}
            onclick={() => navigate(n)}>{n === 15 ? ed.tasks : t[n]}</button
          >
        {/if}
      {/each}
      {#if page === 12 && me.workspace}
        <button
          data-search
          title={t[16]}
          aria-label={t[16]}
          aria-expanded={searching}
          disabled={busy}
          onclick={toggleSearch}
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            aria-hidden="true"
            ><circle cx="10" cy="10" r="7" /><path d="m15 15 6 6" /></svg
          >
        </button>
      {/if}
      <button
        title={t[44]}
        aria-label={t[44]}
        class="reload"
        disabled={busy}
        onclick={() => run(refresh)}
        ><svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"><path d="M20 11a8 8 0 1 0-1 5 M20 4v7h-7" /></svg
        >
        <span class="reload-label">{t[44]}</span></button
      >
    </nav>
    {#if me.workspace && totals?.line_optional && !line && page !== 14}
      <article>
        <p>{coverage[0]} {coverage[1]}</p>
        <button disabled={busy} onclick={() => change("line/request", {})}
          >{coverage[2]}</button
        >
      </article>
    {/if}
    {#if line && page !== 14 && me.workspace}<article
        class={{ compact: line.state !== "pending" }}
      >
        <small data-line-state={line.state}
          >{#if site && line.state === "active"}{managementCopy[
              locale
            ][3]}{:else}{t[7]} · {labels.states[
              line.state as keyof typeof labels.states
            ] ?? line.state}{/if}</small
        >
        {#if line.registration}<small data-registration={line.registration}
            >{regLabel[line.registration]}</small
          >{/if}
        <h2>{line.did}</h2>
        {#if line.state === "pending"}
          <h3>{t[52]} {line.direct ? 2 : 1}/2</h3>
          <p>{t[line.direct ? 11 : 10]}</p>
          <p>{t[54]}</p>
          {#if line.verified}<button
              onclick={() =>
                change("line/confirm", { forwarded: line?.direct })}
              >{t[9]}</button
            >
          {:else}<button
              onclick={() =>
                run(async () => {
                  code = (await api("line/challenges", "POST")).code;
                })}>{t[8]}</button
            >
            {#if code}<h2>{code}</h2>
              {t[57]}
              <button onclick={() => run(refresh)}>{t[44]}</button>{/if}{/if}
        {/if}
      </article>{/if}
    {#if page === 12 && me.workspace}
      {@render mast(t[12], ed.private)}
      {#if drafts.length}
        <button
          class="attention"
          onclick={() => {
            navigate(15);
            filter = "draft";
          }}
          ><span>{ai.draft} · {drafts.length}</span> {drafts[0].title} →</button
        >
      {/if}
      {#if unresolved.length}<button
          class="attention"
          onclick={() => {
            navigate(15);
            filter = "attention";
          }}
          ><span>{termsCopy.pending} · {unresolved.length}</span>
          {unresolved[0].title} →</button
        >{/if}
      <div class={{ inbox: true, selected: !!detail }}>
        <aside>
          {#if searching}<form
              class="row"
              onsubmit={preventDefault(() => {
                if (!busy) run(refresh);
              })}
            >
              <input
                aria-label={t[16]}
                placeholder={t[16]}
                bind:value={query}
              /><button disabled={busy}>{t[51]}</button><button
                type="button"
                class="light"
                onclick={download}>{t[45]}</button
              >
            </form>{/if}
          {#if inboxFailed}<div data-inbox-error role="alert">
              {film.miss}<button disabled={busy} onclick={() => run(refresh)}
                >{t[44]}</button
              >
            </div>
          {:else if callsReady}{#each items as item}
              <button
                class="message"
                aria-pressed={detail?.id === item.id}
                disabled={busy}
                onclick={() => readLetter(item.id)}
                ><small>{date(item.started)} · {outcome(item.outcome)}</small
                ><strong>{item.summary || "…"}</strong><span aria-hidden="true">
                  <svg
                    aria-hidden="true"
                    width="17"
                    height="17"
                    viewBox="0 0 18 18"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.6"><path d="M3 15 15 3M5 3h10v10" /></svg
                  ></span
                ></button
              >
            {:else}<p data-empty>
                {query ? film.noResults : film.empty}
              </p>{/each}
            {#if items.length && items.length % 30 === 0}<button
                data-more
                disabled={busy}
                onclick={() =>
                  run(
                    async () =>
                      (items = [
                        ...items,
                        ...(await api(
                          "calls",
                          "GET",
                          undefined,
                          items.at(-1)?.id,
                        )),
                      ]),
                  )}>{t[18]}</button
              >{/if}
          {/if}
        </aside>
        {#if detail}{#key detail.id}<article class="letter">
              <button class="light" onclick={() => (detail = undefined)}
                >← {t[12]}</button
              >
              <h2 tabindex="-1">{detail.summary || ed.empty}</h2>
              <small>{date(detail.started)} · {outcome(detail.outcome)}</small>
              {#if detail.caller}
                <details>
                  <summary>{recoveryCopy[locale][3]}</summary>
                  <p>{detail.caller}</p>
                </details>
              {/if}
              {#if detail.outcome === "partial"}<p role="status">
                  {follow[3]}
                </p>{/if}
              {#each tasks.filter((row) => row.source_call === detail?.id || row.call_id === detail?.id) as task}
                <section class="event">
                  <small
                    >{film.history} · {date(task.created)} · {ai[
                      task.state
                    ]}</small
                  >
                  <h3>{task.title}</h3>
                  {#if task.result}<p>{task.result}</p>{/if}
                </section>
              {/each}
              {#if detail.outcome !== "active"}<button
                  data-testid="follow-up"
                  onclick={beginFollowUp}
                  disabled={busy || !!question.trim()}>{follow[0]}</button
                >{/if}
              <details>
                <summary>{t[55]}</summary
                >{#each detail.transcript || [] as text}<p>
                    {text}
                  </p>{/each}
              </details>
              <button
                disabled={busy}
                class="danger"
                onclick={() =>
                  change("calls/" + detail?.id, undefined, "DELETE", true)}
                >{t[19]}</button
              >
            </article>
          {/key}{/if}
      </div>
    {:else if page === 15 && me.workspace}
      {@render mast(ed.tasks, ai.tasks)}
      <p>{site ? pilot[4] : ed.note}</p>
      {#if sourceCall}
        <p>
          {follow[1]} · {date(sourceDate)}
          <button
            class="light"
            disabled={busy}
            onclick={() => (sourceCall = draftKey = "")}>{follow[2]}</button
          >
        </p>
      {/if}
      {#if sourceTask}<p>
          {termsCopy.from} · {tasks.find((t) => t.id === sourceTask)?.title}
          <button
            class="light"
            disabled={busy}
            onclick={() => (sourceTask = draftKey = "")}>{follow[2]}</button
          >
        </p>{/if}
      <form class="row compose" onsubmit={preventDefault(saveQuestion)}>
        <label
          >{ai.destination}
          <input
            bind:value={destination}
            oninput={() => {
              booking = false;
              draftKey = "";
            }}
            disabled={busy}
            type="tel"
            autocomplete="off"
            required
            maxlength="16"
            pattern={site ? "[+][1-9][0-9]{6,14}" : "700|[+][1-9][0-9]{6,14}"}
            placeholder="+15145550123"
          />
        </label>
        <input
          bind:value={question}
          oninput={() => {
            booking = false;
            draftKey = "";
          }}
          disabled={busy}
          maxlength="500"
          required
          aria-label={ai.prompt}
          placeholder={film.task}
        />
        <label class="reserve"
          ><input
            type="checkbox"
            disabled={busy || destination === "700"}
            data-booking
            bind:checked={booking}
            onchange={() => (draftKey = "")}
          />{termsCopy.allow}</label
        >
        <button disabled={busy || !question.trim()}>{ai.save}</button>
      </form>
      <div class="filters">
        {#each [["all", ed.all], ["attention", termsCopy.pending], ["draft", ai.draft], ["calling", ai.calling], ["completed", ai.completed], ["cancelled", ai.cancelled]] as option}
          <button
            data-filter={option[0]}
            aria-pressed={filter === option[0]}
            onclick={() => (filter = option[0])}>{option[1]}</button
          >
        {/each}
      </div>
      {#if olderTasks}<button
          class="light"
          disabled={busy}
          data-older
          onclick={() => run(loadOlder)}>{t[18]}</button
        >{/if}
      <article class="tasklist">
        {#each shown as task (task.id)}
          <div class="setting" data-task={task.state}>
            <div>
              <strong>{task.title}</strong>
              {#if task.source_task}<p>
                  {termsCopy.from} · {tasks.find(
                    (t) => t.id === task.source_task,
                  )?.title ?? date(task.created)}
                </p>{/if}
              {#if task.booking}<p
                  data-resolution={task.resolution ?? "pending"}
                >
                  {task.resolution
                    ? termsCopy[task.resolution]
                    : termsCopy.book}
                </p>{/if}
              <p>
                <bdi>{task.destination}</bdi>
                {#if task.chat_required}
                  · {task.subscribed ? ai.connected : ai.watch}{/if}
              </p>
              <p>
                {ai[task.state]} · {date(task.created)}
              </p>
              {#if task.source_call}
                <button
                  class="light"
                  disabled={busy}
                  onclick={() =>
                    run(async () => {
                      const letter = await api("calls/" + task.source_call);
                      navigate(12);
                      detail = letter;
                    })}>{follow[1]}</button
                >
              {/if}
              {#if task.result}<blockquote>
                  <small>{film.result}</small>{task.result}
                </blockquote>{/if}
            </div>
            {#if attention(task)}<button
                data-continue
                disabled={busy || !!question.trim()}
                onclick={() => resume(task)}>{termsCopy.resume}</button
              >{/if}
            {#if task.state === "draft"}
              {#if !site}
                <button
                  disabled={busy ||
                    (line ? line.state !== "active" : !totals?.line_optional) ||
                    !a?.enabled ||
                    (task.chat_required && !task.subscribed) ||
                    tasks.some((t) => t.state === "calling")}
                  onclick={() => approveTask(task)}
                  >{task.destination === "700" ? ai.dial : ai.simulate}</button
                >
              {/if}
              <button
                disabled={busy}
                class="light"
                onclick={() =>
                  change(
                    "tasks/" + task.id + "/cancel",
                    { version: task.version },
                    "POST",
                    true,
                  )}>{ai.cancel}</button
              >{/if}
          </div>
        {:else}<p>{tasks.length ? ed.none : ai.empty}</p>{/each}
      </article>
      <button
        class="light"
        onclick={async () => {
          navigate(13);
          await tick();
          document.getElementById("personal-ai")?.focus();
        }}>{ed.settings} ↗</button
      >
    {:else if page === 13 && a && me.workspace}
      {@render mast(t[13], ed.private)}
      <div class="preferences">
        {#if site && methods}
          <article data-methods>
            <h2>{words[4]}</h2>
            <p>{methods.address}</p>
            <p data-google-status>
              Google · {methods.google
                ? words[7]
                : googleConfigured
                  ? accountInfo[2]
                  : accountInfo[3]}
            </p>
            {#if !methods.google && googleConfigured}
              <button
                disabled={busy}
                onclick={() =>
                  run(async () => {
                    location.assign(
                      (await api("auth/start", "POST", { link: true })).url,
                    );
                  })}>{words[5]}</button
              >
            {/if}
            {#if methods.email}<p>Email · {words[7]}</p>
            {:else if mailConfigured && !linking}
              <button
                disabled={busy}
                onclick={() =>
                  run(async () => {
                    await api("auth/email/start", "POST", {
                      email: methods?.address,
                      link: true,
                    });
                    otp = "";
                    linking = true;
                  })}>{words[6]}</button
              >
            {:else if linking}
              <form
                onsubmit={preventDefault(() =>
                  run(async () => {
                    await api("auth/email/verify", "POST", { code: otp });
                    otp = "";
                    linking = false;
                    await refresh();
                  }),
                )}
              >
                <label
                  >{words[9]}<input
                    required
                    autocomplete="one-time-code"
                    inputmode="numeric"
                    pattern="[0-9]{6}"
                    maxlength="6"
                    bind:value={otp}
                  /></label
                >
                <button disabled={busy}>{words[6]}</button>
                <button
                  type="button"
                  class="light"
                  onclick={() => {
                    linking = false;
                    otp = "";
                  }}>{mail[7]}</button
                >
              </form>
            {/if}
          </article>
        {/if}
        {#if totals}<article>
            <h2>{bill[0]} · {bill[13]}</h2>
            {#if totals.internal}<p>{sponsored}</p>{/if}
            {@render expenses(totals)}
          </article>{/if}
        <article class="assistant">
          <h2>{t[53]}</h2>
          <label>{t[20]}<input maxlength="40" bind:value={a.name} /></label>
          <label
            >{t[21]}<select bind:value={a.voice}
              ><option>marin</option><option>cedar</option></select
            ></label
          >
          <label>{t[22]}<input maxlength="120" bind:value={a.greeting} /></label
          >
          <p>{ai.automatic}</p>
          <label
            >{t[23]}<select bind:value={a.language}
              >{#each languages as l}<option value={l}
                  >{new Intl.DisplayNames([locale], { type: "language" }).of(
                    l,
                  )}</option
                >{/each}</select
            ></label
          >
          <label
            >{t[24]}<select bind:value={a.summary}
              >{#each [...languages, "de", "fr", "es"] as l}<option value={l}
                  >{new Intl.DisplayNames([locale], { type: "language" }).of(
                    l,
                  )}</option
                >{/each}</select
            ></label
          >
          <label
            >{t[25]}<input
              type="number"
              min="1"
              max="30"
              bind:value={a.days}
            /></label
          >
          <label
            ><input type="checkbox" bind:checked={a.enabled} />{t[26]}</label
          >
          <button onclick={() => change("assistant", a, "PATCH")}
            >{t[27]}</button
          >
        </article>
        {#if site && botState}
          <article data-bot>
            <h2>Telegram</h2>
            {#if !botState.available || (botState.linked && !botState.current)}
              <p>{tg.unavailable}</p>
            {:else if botState.linked}
              <p>{botState.full ? tg.detailed : tg.generic}</p>
              {#if botState.delivery === "unknown"}<p>{tg.unknown}</p>
              {:else if botState.delivery === "blocked"}<p>{tg.blocked}</p>{/if}
              <button
                data-test
                disabled={busy}
                onclick={() => configureBot("test")}>{tg.test}</button
              >
            {:else if botState.pending}
              {#if botState.same && botState.current}
                {#if botUrl}<a
                    href={botUrl}
                    target="_blank"
                    rel="noopener noreferrer">{tg.open}</a
                  >{/if}
                <p>{botUrl ? tg.help : tg.resume}</p>
                <label
                  >{tg.code}<input
                    inputmode="numeric"
                    autocomplete="one-time-code"
                    maxlength="6"
                    pattern="[0-9]{6}"
                    bind:value={botCode}
                  /></label
                >
                <label
                  ><input type="checkbox" bind:checked={full} />{tg.full}</label
                >
                <button
                  data-confirm
                  disabled={busy || !/^[0-9]{6}$/.test(botCode)}
                  onclick={() => configureBot("confirm")}>{tg.confirm}</button
                >
              {:else}<p>{tg.other}</p>{/if}
            {:else}
              <p>{tg.info}</p>
              <button
                data-pair
                disabled={busy}
                onclick={() => configureBot("pair")}>{tg.pair}</button
              >
            {/if}
            {#if botState.linked || botState.pending}
              <button
                class="light"
                data-disconnect
                disabled={busy}
                onclick={() => configureBot("disconnect")}
                >{botState.linked ? tg.disconnect : tg.cancel}</button
              >
            {/if}
            {#if botError}<p role="alert">{botError}</p>{/if}
            {#if botNotice}<p role="status">{botNotice}</p>{/if}
          </article>
        {:else if !site}
          <article>
            <h2>Telegram</h2>
            <p>{t[30]}</p>
            {#if !line?.linked}
              <button
                onclick={() =>
                  run(
                    async () =>
                      (link = (await api("telegram/link", "POST")).token),
                  )}>{t[31]}</button
              >
              {#if link}<p>/start {link}</p>
                <label
                  ><input type="checkbox" bind:checked={full} />{t[32]}</label
                ><button onclick={() => change("telegram/confirm", { full })}
                  >{t[33]}</button
                >{/if}
            {/if}
            <button
              class="light"
              onclick={() => change("telegram/link", {}, "DELETE", true)}
              >{t[56]}</button
            >
          </article>
          <article>
            <h2 id="personal-ai" tabindex="-1">{ai.title}</h2>
            <p>{ai.scope}</p>
            <label
              ><input
                type="checkbox"
                data-mcp="history"
                bind:checked={historyAccess}
              />{ai.history}</label
            >
            {#if grant?.active && grant.expires}
              <p>{ai.active} {date(grant.expires)}</p>
              <p data-mcp="scope">
                {ai.history} · {grant.history ? ai.yes : ai.no}
              </p>
              <p>{ai.push} · {grant.subscribed ? ai.yes : ai.no}</p>
              {#if policy}
                <form
                  class="delegation"
                  onsubmit={preventDefault(saveDelegation)}
                >
                  <h3>{ai.delegation}</h3>
                  <p
                    data-testid="delegation-status"
                    data-enabled={policy.enabled}
                    role="status"
                  >
                    {policy.enabled ? ai.enabled : ai.disabled} · {ai.today} · {policy.used_calls}/{policy.daily_calls}
                    · {(policy.used_micro_eur / 1000000).toLocaleString(
                      locale,
                      {
                        maximumFractionDigits: 6,
                      },
                    )} €
                  </p>
                  <label
                    ><input
                      type="checkbox"
                      data-testid="delegate"
                      bind:checked={delegated}
                      disabled={busy}
                    />{ai.delegate}</label
                  >
                  <p>{ai.boundaries}</p>
                  {#if delegated}
                    <fieldset disabled={busy}>
                      <legend>{ai.routes}</legend>
                      {#each Object.entries(regions) as [code, prefix]}
                        <label
                          ><input
                            type="checkbox"
                            bind:group={destinations}
                            value={code}
                          />{regionNames.of(code)}
                          <small>{prefix}</small></label
                        >
                      {/each}
                    </fieldset>
                    <p>{ai.authority}</p>
                    {#each permissions as pair, i}
                      <fieldset disabled={busy}>
                        <legend>{String(i + 1).padStart(2, "0")}</legend>
                        <label
                          >{ai.trusted}<input
                            data-testid="trusted-number"
                            type="tel"
                            autocomplete="off"
                            placeholder="+14165550124"
                            pattern={"[+][1-9][0-9]{6,14}"}
                            required
                            oninput={() => (pair.booking = false)}
                            bind:value={pair.number}
                          /></label
                        >
                        <label
                          >{ai.exact}<input
                            data-testid="trusted-question"
                            maxlength="256"
                            required
                            oninput={() => (pair.booking = false)}
                            bind:value={pair.question}
                          /></label
                        >
                        <label class="reserve"
                          ><input
                            type="checkbox"
                            bind:checked={pair.booking}
                          />{termsCopy.allow}</label
                        >
                        {#if permissions.length > 1}<button
                            type="button"
                            class="light"
                            onclick={() => permissions.splice(i, 1)}
                            >{ai.remove}</button
                          >{/if}
                      </fieldset>
                    {/each}
                    {#if permissions.length < 12}<button
                        type="button"
                        class="light"
                        disabled={busy}
                        onclick={() =>
                          permissions.push({ number: "", question: "" })}
                        >{ai.add}</button
                      >{/if}
                    <div class="limits">
                      <label
                        >{ai.maxCalls}<input
                          type="number"
                          data-testid="daily-calls"
                          required
                          min="1"
                          max="10"
                          step="1"
                          bind:value={maxCalls}
                        /></label
                      >
                      <label
                        >{ai.maxCost}<input
                          type="number"
                          data-testid="daily-eur"
                          required
                          min="0.000001"
                          max="0.2"
                          step="0.000001"
                          bind:value={maxCost}
                        /></label
                      >
                    </div>
                  {/if}
                  <button
                    data-testid="save-delegation"
                    disabled={busy ||
                      (delegated
                        ? !destinations.length ||
                          permissions.some(
                            (p) => !p.number || !p.question.trim(),
                          )
                        : !policy.enabled)}
                    >{delegated ? ai.apply : ai.stop}</button
                  >
                </form>
              {/if}
              {#if accessKey}
                <label
                  >{ai.token}<input
                    data-mcp="token"
                    readonly
                    type="password"
                    autocomplete="off"
                    value={accessKey}
                    onfocus={(e) => e.currentTarget.select()}
                  /></label
                >
                <button
                  onclick={() =>
                    run(async () => {
                      await navigator.clipboard.writeText(accessKey);
                      accessKey = "";
                    })}>{ai.copy}</button
                >
                <button class="light" onclick={() => (accessKey = "")}
                  >{ai.hide}</button
                >
              {/if}
              <button
                data-mcp="revoke"
                disabled={busy}
                onclick={() => change("mcp", {}, "DELETE", true)}
                >{ai.revoke}</button
              >
            {:else}
              <label
                ><input
                  data-mcp="consent"
                  type="checkbox"
                  bind:checked={consent}
                />{ai.consent}</label
              >
              <button
                data-mcp="issue"
                disabled={!consent || busy}
                onclick={() =>
                  run(async () => {
                    accessKey = (
                      await api("mcp", "POST", {
                        consent,
                        history: historyAccess,
                      })
                    ).token;
                    consent = false;
                    historyAccess = false;
                    oauthHistory = false;
                    await refresh();
                  })}>{ai.issue}</button
              >
            {/if}
          </article>
        {/if}
      </div>
      {#if line}<article class="disconnect">
          <h2>{ed.line}</h2>
          <p>{t[29]}</p>
          <button
            class="danger"
            onclick={() => change("line/disconnect", {}, "POST", true)}
            >{t[28]}</button
          >
        </article>{/if}
    {:else if page === 14 && me.admin && health && usage}
      {@render mast(t[14], ed.admin)}
      <div class="desk">
        <nav aria-label={t[14]}>
          {#each panels as section}
            <button
              data-panel={section}
              class={{ light: panel !== section }}
              aria-pressed={panel === section}
              onclick={() => {
                selectPanel(section);
              }}
              >{section === "asterisk"
                ? "Asterisk"
                : section === "charges"
                  ? bill[0]
                  : section === "mail"
                    ? mc.title
                    : labels[section]}</button
            >
          {/each}
        </nav>
        <div class="tools">
          {#if panel === "access"}
            {#if quarantine || health.failures || invites.length || blockedSessions.length || health.blocked || health.uncertain}
              <section data-decisions>
                <h2>{film.decisions}</h2>
                {#if blockedSessions.length || health.blocked}<a href="#blocked"
                    >{labels.metrics.blocked} · {health.blocked ||
                      blockedSessions.length} ↓</a
                  >{/if}
                {#if health.uncertain}<button
                    onclick={() => selectPanel("charges")}
                    >{labels.metrics.uncertain} · {health.uncertain} →</button
                  >{/if}
                {#if quarantine}<button
                    data-review="numbers"
                    onclick={() => selectPanel("numbers")}
                    >{film.quarantine} · {quarantine} →</button
                  >{/if}
                {#if health.failures}<button
                    data-review="audit"
                    onclick={() => selectPanel("audit")}
                    >{film.failure} · {health.failures} →</button
                  >{/if}
                {#if invites.length}<a href="#invitations"
                    >{film.pending} · {invites.length} ↓</a
                  >{/if}
              </section>{/if}
            <article data-admin="members">
              <h2>{labels.members}</h2>
              {#each members as m}
                <div class="setting">
                  <div>
                    <strong>{m.email}</strong>
                    <p>{m.did || "—"}</p>
                  </div>
                  <button
                    data-member={m.disabled ? "disabled" : "enabled"}
                    disabled={busy}
                    class={{ danger: !m.disabled }}
                    onclick={() => {
                      if (confirm(m.disabled ? t[50] : labels.warning))
                        change("admin/members/" + m.id + "/access", {
                          version: m.version,
                          disabled: !m.disabled,
                        });
                    }}>{m.disabled ? labels.enable : labels.disable}</button
                  >
                </div>
              {:else}<p>{labels.empty}</p>{/each}
            </article>
            <article>
              <details data-invite>
                <summary>+ {t[34]}</summary>
                <label
                  >Email<input
                    type="email"
                    placeholder="u1@example.invalid"
                    bind:value={email}
                  /></label
                >
                <label
                  ><input
                    data-testid="internal-plan"
                    type="checkbox"
                    bind:checked={internal}
                  />{sponsored}</label
                >
                {#if internal}<label
                    ><input
                      type="checkbox"
                      bind:checked={optionalLine}
                    />{coverage[0]}</label
                  >{/if}
                <button
                  onclick={() =>
                    run(async () => {
                      const r = await api("admin/invitations", "POST", {
                        email,
                        internal,
                        ...(internal && optionalLine
                          ? { outbound_only: true }
                          : {}),
                      });
                      issued = r.invite;
                      issuedId = r.id;
                      email = "";
                      internal = false;
                      optionalLine = false;
                      await refresh();
                    })}>{t[34]}</button
                >
                {#if issued}<p>{issued}</p>{/if}
              </details>
              <h3 id="invitations">{termsCopy.pending}</h3>
              {#each invites as invitation}
                <div class="setting">
                  <div>
                    <strong>{invitation.email}</strong
                    >{#if invitation.internal}<p>{sponsored}</p>{/if}
                    <p>{labels.until} {date(invitation.expires)}</p>
                  </div>
                  <button
                    class="light"
                    disabled={busy}
                    onclick={() =>
                      change(
                        "admin/invitations/" + invitation.id,
                        {},
                        "DELETE",
                        true,
                      )}>{t[56]}</button
                  >
                </div>
              {:else}<p>{labels.empty}</p>{/each}
            </article>
            <div class="grid">
              <article>
                <h2 id="blocked">{t[36]}</h2>
                {#if blockedSessions.length}
                  <h3>{recoveryCopy[locale][0]}</h3>
                  {#each blockedSessions as slot (slot.id)}
                    <p>{date(slot.started)} · <code>{slot.id}</code></p>
                    {#if slot.session_tag}
                      <p style="overflow-wrap:anywhere">
                        SHA-256 · <code>{slot.session_tag}</code>
                      </p>
                    {/if}
                    <button
                      disabled={busy}
                      onclick={() => {
                        if (confirm(recoveryCopy[locale][2]))
                          void run(async () => {
                            await api("admin/blocked-sessions", "POST", {
                              id: slot.id,
                              proof: slot.proof,
                              closure: "confirmed",
                            });
                            await refresh();
                          });
                      }}>{recoveryCopy[locale][1]}</button
                    >
                  {/each}
                {/if}
                <div class="metrics">
                  {#each Object.entries(health) as [k, v]}<p>
                      {labels.metrics[k as keyof typeof labels.metrics] ??
                        k}<strong>{v}</strong>
                    </p>{/each}
                </div>
              </article>
              <article data-admission>
                <h2>
                  {{
                    ru: "Внутренний учёт",
                    it: "Contabilità interna",
                    en: "Internal accounting",
                  }[locale]}
                </h2>
                <p>
                  {{
                    ru: "Учтено после звонков",
                    it: "Registrato dopo le chiamate",
                    en: "Recorded after calls",
                  }[locale]}
                </p>
                <strong class="money"
                  >{(usage.spent / 1e6).toLocaleString(locale, {
                    style: "currency",
                    currency: "EUR",
                    maximumFractionDigits: 6,
                  })}</strong
                >
                <p>
                  {labels.metrics.held} · {(usage.held / 1e6).toLocaleString(
                    locale,
                    {
                      style: "currency",
                      currency: "EUR",
                      maximumFractionDigits: 6,
                    },
                  )}
                </p>
              </article>
            </div>
          {:else if panel === "mail" && activeMail}
            <article>
              <h2>{mc.title}</h2>
              <p>{site ? setupCopy[locale][2] : mc.local}</p>
              <strong
                data-mail="active"
                data-version={activeMail.version}
                style="overflow-wrap:anywhere"
                >{mc.active} · {activeMail.provider} · {activeMail.sender} · {activeMail.slot}
                · v{activeMail.version}</strong
              >
              <p>
                <button
                  class="light"
                  disabled={busy || (site && !activeMail.version)}
                  data-mail="test"
                  onclick={() => mailAction("test")}>{mc.test}</button
                >
              </p>
              {#if mailOutcome}<p
                  role="status"
                  data-mail="result"
                  data-outcome={mailOutcome}
                >
                  {mailOutcome === "accepted"
                    ? mc.accepted
                    : mailOutcome === "rejected"
                      ? mc.rejected
                      : mailOutcome === "blocked"
                        ? mc.blocked
                        : mc.unknown}
                </p>{/if}
              <h3>{mc.stats}</h3>
              <p>
                {mc.accepted} · {activeMail.accepted}<br />{mc.rejected} · {activeMail.rejected}<br
                />{mc.unknown} · {activeMail.unknown}<br />{mc.blocked} · {activeMail.blocked}
              </p>
              {#if activeMail.unknown}<p>{mc.notice}</p>{/if}
            </article>
            <article>
              <label
                >{mc.provider}<select
                  disabled={busy}
                  data-mail="provider"
                  bind:value={mailDraft.provider}
                  onchange={(e) => {
                    clearCheck();
                    if (e.currentTarget.value === "postmark") {
                      mailDraft.sender = "secretary@example.invalid";
                      mailDraft.slot = "A";
                    }
                  }}
                  >{#if !site}<option value="postmark">Postmark</option
                    >{/if}<option value="proton">Proton Mail SMTP</option
                  ></select
                ></label
              >
              {#if mailDraft.provider === "proton"}
                <p>SMTP · 587 · STARTTLS · AUTH PLAIN</p>
                <label
                  >{mc.from}<input
                    disabled={busy}
                    type="email"
                    data-mail="sender"
                    bind:value={mailDraft.sender}
                    oninput={clearCheck}
                  /></label
                >
                <label
                  >{mc.slot}<select
                    disabled={busy}
                    data-mail="slot"
                    bind:value={mailDraft.slot}
                    onchange={clearCheck}
                    ><option>A</option><option>B</option></select
                  ></label
                >
                {#if credential}
                  <p
                    data-mail="generation"
                    data-revision={credential.generation}
                  >
                    {ui.generation} · {credential.generation} · {ui.states[
                      credential.state as keyof typeof ui.states
                    ] ?? labels.unknown}
                  </p>
                  {#if credential.slot !== activeMail.slot}
                    <button
                      class="light"
                      disabled={busy || credential.state === "pending"}
                      data-mail="rotate"
                      onclick={() => mailAction("rotate")}>{mc.rotate}</button
                    >
                  {/if}
                  <p>{mc.hint}</p>
                {/if}
              {/if}
              <button
                data-mail="check"
                disabled={busy ||
                  (mailDraft.provider === "proton" &&
                    credential?.state !== "ready")}
                onclick={() => mailAction("check")}
                >{mailDraft.provider === "proton"
                  ? mc.check
                  : mc.review}</button
              >
              {#if checkedMail && checkedMail.snapshot === JSON.stringify(mailDraft)}
                <p>
                  {mailDraft.provider === "proton" ? mc.ready : mc.postmark}
                </p>
                <p style="overflow-wrap:anywhere">
                  {mailDraft.provider} · {mailDraft.sender} · {mailDraft.slot}
                </p>
                <button
                  data-mail="apply"
                  disabled={busy}
                  onclick={() => mailAction("apply")}>{mc.apply}</button
                >
              {/if}
            </article>
          {:else if panel === "charges"}
            <p>{accountInfo[6]}</p>
            {#if managed && lines.length}
              <article data-line-fee>
                <h2>{feeLabels[0]}</h2>
                <p>{feeLabels[2]}</p>
                <label
                  >{t[7]}<select bind:value={feeLine}>
                    {#each lines as l}<option value={l.id}
                        >{l.did} · {l.ingress}</option
                      >{/each}
                  </select></label
                >
                <label
                  >{feeLabels[1]}<input
                    type="month"
                    name="period"
                    placeholder="YYYY-MM"
                    bind:value={feePeriod}
                  /></label
                >
                <label
                  >{bill[8]}<input
                    name="reference"
                    maxlength="128"
                    autocomplete="off"
                    bind:value={feeRef}
                  /></label
                >
                <label
                  >{bill[9]}<input
                    name="amount"
                    inputmode="decimal"
                    pattern={euroPattern}
                    maxlength="11"
                    bind:value={feeText}
                  /></label
                >
                <button
                  data-review
                  disabled={busy ||
                    !feeLine ||
                    !feePeriod ||
                    !/^[a-zA-Z0-9._-]{8,128}$/.test(feeRef) ||
                    fee.amount < 0 ||
                    fee.amount > 1_000_000_000}
                  onclick={() => recordFee(false)}>{bill[10]}</button
                >
                {#if feePlan && JSON.stringify(feePlan.request) === JSON.stringify(fee)}
                  <p>
                    {lines.find((l) => l.id === feeLine)?.did} · {feePeriod} · {cash(
                      fee.amount,
                      locale,
                    )}
                  </p>
                  <button
                    disabled={busy}
                    data-record
                    onclick={() => recordFee(true)}>{bill[11]}</button
                  >
                {/if}
                {#if fees.some((f) => f.line === feeLine)}
                  <p>
                    {feeLabels[3]} · {cash(
                      fees
                        .filter((f) => f.line === feeLine)
                        .reduce((s, f) => s + f.amount, 0),
                      locale,
                    )}
                  </p>
                  {#each fees.filter((f) => f.line === feeLine) as row}
                    <p data-receipt={row.period}>
                      {row.period} · {cash(row.amount, locale)}
                    </p>
                  {/each}
                {/if}
              </article>
            {/if}
            {#if charge}
              <article data-charge={charge.invoiced}>
                <label
                  >{bill[5]}<select
                    data-bill-call
                    onchange={clearInvoice}
                    bind:value={chargeId}
                    >{#each charges as c}<option value={c.id}
                        >{date(c.started)} · {c.id.slice(0, 8)}</option
                      >{/each}</select
                  ></label
                >
                <p style="overflow-wrap:anywhere">
                  {charge.id} · {charge.rate}
                </p>
                {@render expenses(charge)}
                <label
                  >{bill[6]}<select
                    data-bill-provider
                    onchange={clearInvoice}
                    bind:value={provider}
                    ><option value="openai">OpenAI</option><option
                      value="carrier">{bill[7]}</option
                    ></select
                  ></label
                >
                <label
                  >{bill[8]}<input
                    data-invoice="reference"
                    maxlength="128"
                    bind:value={reference}
                  /></label
                >
                <label
                  >{bill[9]}<input
                    data-invoice="amount"
                    inputmode="decimal"
                    pattern={euroPattern}
                    maxlength="11"
                    bind:value={amountText}
                  /></label
                >
                <button
                  data-invoice="preview"
                  disabled={busy ||
                    reference.length < 8 ||
                    !Number.isInteger(amount) ||
                    amount < 1 ||
                    amount > 1_000_000_000 ||
                    !!(provider === "carrier" ? charge.carrier : charge.openai)}
                  onclick={reviewInvoice}>{bill[10]}</button
                >
                {#if billPreview && JSON.stringify(invoice) === JSON.stringify(billPreview.request)}
                  <p>
                    {bill[2]} · {cash(billPreview.plan.invoiced, locale)} · {bill[3]}
                    · {cash(billPreview.plan.budget, locale)}
                  </p>
                  <button
                    data-invoice="apply"
                    disabled={busy}
                    onclick={recordInvoice}>{bill[11]}</button
                  >
                {/if}
              </article>
            {:else}<p>{labels.empty}</p>{/if}
          {:else if managed && (panel === "numbers" || panel === "asterisk")}
            <article>
              <h2>{managementCopy[locale][0]}</h2>
              <p>{managementCopy[locale][1]}</p>
              <a class="pilot-link" href="/pilot"
                >{managementCopy[locale][2]} →</a
              >
            </article>
            {#each lines as item}<article>
                <strong>{item.did}</strong> · {item.ingress}
                <p>
                  {item.state === "active"
                    ? managementCopy[locale][3]
                    : (labels.states[
                        item.state as keyof typeof labels.states
                      ] ?? item.state)}
                </p>
                {#if item.registration}<small
                    data-registration={item.registration}
                    >{regLabel[item.registration]}</small
                  >{/if}
              </article>{/each}
          {:else if panel === "numbers"}
            <article>
              <h2>{t[35]}</h2>
              <p>{labels.inventory}</p>
              <label>DID<input bind:value={did} /></label>
              <label>{labels.route}<input bind:value={ingress} /></label><label
                >{labels.ref}<input bind:value={secret_ref} /></label
              >
              {#if !site}
                <label
                  ><input
                    type="checkbox"
                    bind:checked={sharedLine}
                  />{coverage[1]}</label
                >
              {/if}
              <button
                onclick={() =>
                  change("admin/lines", {
                    did,
                    ingress,
                    secret_ref,
                    ...(sharedLine ? { shared: true } : {}),
                  })}>{t[35]}</button
              >
            </article>
            {#each lines as l (l.id)}
              <article data-line={l.id}>
                <strong>{l.did}</strong> · {labels.states[
                  l.state as keyof typeof labels.states
                ] ?? l.state}
                <p>{labels.route} · {l.ingress}</p>
                <p>
                  SIP · {l.registered ? date(l.registered) : labels.unknown}
                </p>
                {#if ["active", "suspended", "quarantine"].includes(l.state)}
                  <fieldset disabled={busy}>
                    <label
                      >{t[59]}<input
                        required
                        name="reason"
                        bind:value={reasonByLine[l.id]}
                      /></label
                    >
                    {#if l.state === "quarantine"}
                      <label
                        ><input
                          name="cancelled"
                          type="checkbox"
                          checked={checkedLine === l.id}
                          onchange={(e) =>
                            (checkedLine = e.currentTarget.checked ? l.id : "")}
                        />{t[58]} · {l.did}</label
                      >
                    {/if}
                    {#each l.state === "quarantine" ? ["retired", "available"] : l.state === "active" ? ["suspended"] : ["active"] as state}
                      <button
                        type="button"
                        onclick={() => transition(l, state)}
                        class={{ danger: state === "retired" }}
                        disabled={busy ||
                          !reasonByLine[l.id]?.trim() ||
                          (state === "available" && checkedLine !== l.id)}
                      >
                        {labels.actions[
                          state as keyof typeof labels.actions
                        ]}</button
                      >
                    {/each}
                  </fieldset>
                {/if}
              </article>{/each}
          {:else if panel === "asterisk" && site}
            <article>
              <h2>Asterisk PJSIP</h2>
              <a class="pilot-link" href="/pilot">{pilot[0]} →</a>
            </article>
          {:else if panel === "asterisk"}
            <div class="setting">
              <h2>Asterisk · PJSIP</h2>
              <button class="light" disabled={busy} onclick={() => run(loadSip)}
                >{t[44]}</button
              >
            </div>
            <p>{sx.description}</p>
            {#each routes as row (row.line)}
              <article data-outcome={row.outcome}>
                <div class="setting">
                  <strong>{row.did} · {row.ingress}</strong>
                  <span
                    >{row.registered
                      ? sx.registered
                      : row.healthy
                        ? sx.ready
                        : sx.unknown}</span
                  >
                </div>
                <p>
                  {sx.current} v{row.active} · {sx.draft} v{row.draft}
                  {#if row.previous !== null}
                    · {sx.previous} v{row.previous}{/if}
                </p>
                <strong
                  >{sx.states[row.outcome as keyof typeof sx.states] ??
                    labels.unknown}</strong
                >
                {#if ["blocked", "pending"].includes(row.outcome)}
                  <p>{sx.wait}</p>
                  {#if row.outcome === "blocked"}<button
                      disabled={busy}
                      onclick={() => commitSip(row, true)}>{sx.retry}</button
                    >{/if}
                {:else if ["available", "suspended"].includes(row.state)}
                  <div class="setting">
                    <button
                      data-sip="edit"
                      class="light"
                      disabled={busy}
                      onclick={() =>
                        run(async () => {
                          await refresh();
                          editProfile("sip-" + row.line);
                          panel = "integrations";
                        })}>{sx.edit}</button
                    >
                    {#if row.draft > 0 && row.active !== row.draft}<button
                        data-sip="apply"
                        disabled={busy || !row.healthy}
                        onclick={() => reviewSip(row, "apply")}
                        >{sx.apply}</button
                      >{/if}
                    {#if row.previous !== null}<button
                        class="light"
                        data-sip="rollback"
                        disabled={busy || !row.healthy}
                        onclick={() => reviewSip(row, "rollback")}
                        >{sx.rollback}</button
                      >{/if}
                  </div>
                  {#if pendingSip?.request.line === row.line}
                    <section data-sip="plan">
                      <h3>
                        v{pendingSip.plan.before} → v{pendingSip.plan.after}
                      </h3>
                      <pre>{pendingSip.plan.config || sx.remove}</pre>
                      <p>{sx.warning}</p>
                      <div class="setting">
                        <button
                          data-sip="confirm"
                          disabled={busy}
                          onclick={() => commitSip(row)}>{sx.confirm}</button
                        >
                        <button
                          class="light"
                          onclick={() => (pendingSip = undefined)}
                          >{sx.cancel}</button
                        >
                      </div>
                    </section>
                  {/if}
                {:else}<p>{sx.locked}</p>{/if}
              </article>
            {:else}{#if !busy}<p>{labels.empty}</p>{/if}{/each}
          {:else if panel === "integrations"}
            {#if managed}
              {#if site && methods}
                <article data-personal>
                  <h2>{accountInfo[4]}</h2>
                  <p>
                    Google · {methods.google
                      ? words[7]
                      : googleConfigured
                        ? accountInfo[2]
                        : accountInfo[3]}
                  </p>
                  <p>
                    Telegram · {!botState?.available ||
                    (botState.linked && !botState.current)
                      ? accountInfo[3]
                      : !botState.linked
                        ? accountInfo[5]
                        : botState.full
                          ? tg.detailed
                          : tg.generic}
                  </p>
                  {#if botState?.linked && botState.current && botState.delivery === "unknown"}<p
                    >
                      {tg.unknown}
                    </p>{:else if botState?.linked && botState.current && botState.delivery === "blocked"}<p
                    >
                      {tg.blocked}
                    </p>{/if}
                  <button onclick={() => navigate(13)}
                    >{accountInfo[4]} →</button
                  >
                </article>
              {/if}
              <article>
                <h2>{managementCopy[locale][0]}</h2>
                <p>{managementCopy[locale][1]}</p>
                <a class="pilot-link" href="/pilot"
                  >{managementCopy[locale][2]} →</a
                >
              </article>
            {:else}
              <article>
                <h2>{labels.provider}</h2>
                <p>{labels.description}</p>
                {#each integrations as item}
                  <div class="setting">
                    <strong>{item.provider}</strong><span
                      >{item.mode === "synthetic"
                        ? labels.test
                        : labels.unknown}</span
                    >
                  </div>
                {/each}
              </article>
            {/if}
            <article>
              <h2>{ui.title}</h2>
              <p>{site ? setupCopy[locale][3] : ui.hint}</p>
              <fieldset disabled={busy}>
                <label
                  >{ui.target}<select
                    data-config="target"
                    value={draft.target}
                    onchange={(e) => editProfile(e.currentTarget.value)}
                  >
                    {#each Object.entries(services).filter(([id]) => !managed || ["google", "telegram"].includes(id)) as [id, title]}<option
                        value={id}>{title}</option
                      >{/each}
                    {#if !managed}<option value="tariff">{ui.rates}</option
                      >{/if}
                    {#each lines.filter((l) => !managed && ["available", "suspended"].includes(l.state)) as l}
                      <option value={"sip-" + l.id}>SIP · {l.did}</option>
                    {/each}
                  </select></label
                >
                <strong data-config="version"
                  >{saved ? ui.saved : ui.previous} · v{draft.version}
                  {draft.slot ? "· " + (current?.slot ?? "A") : ""}</strong
                >
                {#if draft.target === "tariff"}
                  <p>{ui.units}</p>
                  <div class="prices">
                    {#each rates as k, i}
                      <label
                        >{ui.names[i]}<input
                          type="number"
                          min="1"
                          step="1"
                          bind:value={draft[k]}
                        /></label
                      >
                    {/each}
                  </div>
                {:else}
                  <label
                    >{ui.slot}<select data-config="slot" bind:value={draft.slot}
                      ><option>A</option><option>B</option></select
                    ></label
                  >
                  {#if selected}
                    <div class="setting">
                      <strong
                        data-config="generation"
                        data-generation={selected.generation}
                        >{ui.generation} · {selected.generation} · {ui.states[
                          selected.state as keyof typeof ui.states
                        ] ?? labels.unknown}</strong
                      >
                      {#if (current?.slot ?? "A") !== selected.slot}
                        <button
                          class="light"
                          data-config="rotate"
                          disabled={selected.state === "pending"}
                          onclick={rotate}>{ui.rotate}</button
                        >
                      {/if}
                    </div>
                  {/if}
                  {#if ["responses", "telegram", "realtime"].includes(draft.target)}
                    <label
                      ><input
                        type="checkbox"
                        data-config="pause"
                        bind:checked={draft.paused}
                      />{ui.pause}</label
                    >
                  {/if}
                  {#if draft.target.startsWith("sip-")}
                    <label
                      >{ui.host}<input
                        autocomplete="off"
                        placeholder="sip.example.invalid"
                        bind:value={draft.host}
                      /></label
                    >
                    <label
                      >{ui.account}<input
                        autocomplete="off"
                        data-sip="account"
                        bind:value={draft.account}
                      /></label
                    >
                    <div class="prices">
                      <label
                        >{ui.port}<input
                          type="number"
                          min="1"
                          max="65535"
                          bind:value={draft.port}
                        /></label
                      >
                      <label
                        >{ui.transport}<select bind:value={draft.transport}
                          >{#each ["tls", "tcp", "udp"] as protocol}<option
                              value={protocol}>{protocol.toUpperCase()}</option
                            >{/each}</select
                        ></label
                      >
                    </div>
                  {/if}
                {/if}
                <button
                  data-config="preview"
                  disabled={!!selected && selected.state !== "ready"}
                  class="light"
                  onclick={reviewProfile}>{ui.preview}</button
                >
                {#if preview && snapshot === JSON.stringify(draft)}
                  <h3>
                    {ui.review} · v{preview.version}
                    {draft.slot ? "· " + draft.slot : ""}
                  </h3>
                  {#if preview.registration}<pre>{preview.registration}</pre>{/if}
                  {#if preview.hold}<p data-config="hold">
                      {ui.quote} · {cash(preview.hold, locale)}
                    </p>{/if}
                  <button data-config="apply" onclick={saveProfile}
                    >{ui.apply}</button
                  >
                {/if}
              </fieldset>
            </article>
          {:else}
            <article>
              <h2>{ed.archive}</h2>
              {#each audit as row}<div class="setting">
                  <small>{date(row.created)}</small>{row.action}
                </div>{:else}<p>{labels.empty}</p>{/each}
            </article>
          {/if}
        </div>
      </div>
    {/if}
  {/if}
  <footer>
    <div class="policy">
      <strong>{info.free}</strong>
      <a class="support" href="mailto:{support}">{support}</a>
      <div class="resources">
        {#if published && !me && !direct}{#each languages as code}<a
              data-sveltekit-reload
              lang={code}
              hreflang={code}
              href={home(code as Language)}
              >{languageLabels[code as Language]}</a
            >{/each}{/if}
        {#each pages as slug}<a
            data-sveltekit-reload
            href="/{locale}/{slug}.html">{info[slug]}</a
          >{/each}
      </div>
      {#if me && !site}<p>{t[49]} {ai.privacy} {t[29]}</p>{/if}
    </div>
    <button class="ticket" onclick={() => ticket.showModal()}
      >Milano · 19:33 ✳</button
    >
  </footer>
  <dialog bind:this={ticket}>
    <small>Milano / Omaggio № 01</small><strong>1933</strong>
    <h2>Palazzo dell’Arte</h2>
    <p>{ed.ticket}</p>
    <button onclick={() => ticket.close()}>{ed.close}</button>
  </dialog>
</main>

<style>
  :global(body) {
    margin: 0;
    --pad: clamp(20px, 6vw, 112px);
    --forest: #183925;
    --paper: white;
    --rule: #dce4dc;
    --muted: #526458;
    --font: Onest, system-ui, sans-serif;
    background: #f8faf7;
    color: #142118;
    font: 450 16px/1.48 var(--font);
  }
  :global(body:has(dialog[open])) {
    overflow: hidden;
  }
  :global(*) {
    box-sizing: border-box;
  }
  :global(:focus-visible) {
    outline: 3px solid #19709c;
    outline-offset: 3px;
  }
  header,
  nav,
  .row,
  .setting,
  .mast,
  .compact,
  .filters,
  footer,
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  header,
  nav,
  .row,
  .setting,
  .filters {
    flex-wrap: wrap;
  }
  header {
    padding: 15px max(5%, (100% - 1260px)/2);
    border-bottom: 1px solid var(--rule);
  }
  .brand {
    margin-right: auto;
    letter-spacing: -0.05em;
    font-size: 22px;
    gap: 7px;
  }
  main {
    width: min(90%, 1120px);
    margin: 24px auto;
    overflow-wrap: anywhere;
  }

  h1,
  h2,
  h3,
  p {
    margin: 0 0 14px;
  }
  h1,
  h2,
  .message strong,
  .money,
  dialog strong {
    font: 580 clamp(32px, 3.2vw, 54px)/1.04 var(--font);
    letter-spacing: -0.045em;
  }
  h2 {
    font-size: clamp(22px, 2vw, 30px);
    line-height: 1.13;
  }
  h3 {
    margin-top: 20px;
    font-size: 18px;
  }
  p,
  footer {
    color: var(--muted);
  }
  small {
    font-size: 12px;
    font-weight: 650;
    letter-spacing: 0.055em;
    color: var(--forest);
  }
  .mast {
    justify-content: space-between;
    margin: 20px 0 24px;
    min-height: 56px;
  }
  .mast small,
  .compact small,
  .message small,
  .letter small {
    display: block;
    letter-spacing: 0;
  }
  .mast h1 {
    margin: 6px 0 0;
  }
  .operator .mast {
    min-height: 0;
    margin: 20px 0;
  }

  article,
  .message,
  .tasklist {
    background: var(--paper);
    border: 1px solid var(--rule);
    padding: clamp(18px, 2.4vw, 32px);
    margin: 18px 0;
    min-width: 0;
    border-radius: 22px;
  }
  article > :last-child,
  .setting p,
  footer p {
    margin-bottom: 0;
  }
  .delegation {
    margin: 22px 0;
    padding: 18px 0;
    border-block: 1px solid var(--rule);
  }
  .delegation h3 {
    font: 1.5rem var(--font);
    margin: 0;
  }
  .delegation p,
  .delegation small {
    color: var(--muted);
    font-size: 0.9rem;
  }
  .delegation fieldset {
    display: block;
    min-width: 0;
  }
  .delegation fieldset label {
    margin: 8px 0;
  }
  .limits {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
    gap: 10px;
  }
  article.compact {
    justify-content: space-between;
    background: none;
    padding: 15px 0;
    border: none;
    border-bottom: 1px solid var(--rule);
    margin: 0;
  }
  .compact h2 {
    margin: 0;
    font: 600 16px system-ui;
    letter-spacing: 0.01em;
  }
  button,
  input,
  select {
    font: inherit;
    max-width: 100%;
    min-width: 0;
    color: inherit;
  }
  input,
  select {
    border: 1px solid #bfcfc1;
    border-radius: 12px;
    background: white;
    padding: 10px 12px;
    color: #162619;
  }
  input[type="checkbox"] {
    accent-color: var(--forest);
    width: 19px;
    height: 19px;
    vertical-align: middle;
    margin: 0 9px 2px 0;
  }
  label {
    display: block;
    font-weight: 550;
    margin: 16px 0;
  }
  label input:not([type="checkbox"]),
  label select {
    display: block;
    width: 100%;
    font-weight: 400;
    margin-top: 5px;
  }
  button {
    border: 1px solid transparent;
    cursor: pointer;
    background: var(--forest);
    color: white;
    padding: 10px 19px;
    font-size: 15px;
    min-height: 44px;
    font-weight: 600;
    border-radius: 32px;
    overflow-wrap: anywhere;
  }
  button:hover:enabled {
    box-shadow: 0 0 0 2px #6bab7480;
  }
  button:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }
  button.light,
  .filters button,
  .primary button,
  .desk nav button {
    color: #152b1d;
    background: #e5efe5;
  }
  button.danger {
    color: #a12716;
    background: #fff6ee;
    border-color: #c77162;
    margin-top: 12px;
  }
  button + button {
    margin: 6px 0 0 6px;
  }
  nav button + button,
  .row button + button,
  .setting button + button,
  .filters button + button {
    margin: 0;
  }
  .primary {
    border-bottom: 1px solid var(--rule);
    padding: 0 0 16px;
    gap: 6px;
  }
  .primary button,
  .desk nav button,
  .filters button {
    background: none;
  }
  .primary .reload {
    margin-left: auto;
    color: var(--muted);
  }

  .primary [aria-pressed="true"],
  .filters [aria-pressed="true"] {
    color: white;
    background: #183925;
  }
  .row {
    margin: 0 0 24px;
    gap: 8px;
  }
  .row input {
    flex: 1;
  }
  .message {
    position: relative;
    display: block;
    width: 100%;
    text-align: left;
    color: inherit;
    margin: 0;
    border: 0;
    border-top: 1px solid var(--rule);
    border-radius: 0;
    padding: 24px 60px 24px 24px;
  }
  .message strong {
    font-size: clamp(21px, 2.15vw, 30px);
    display: block;
    letter-spacing: -0.02em;
    line-height: 1.23;
    margin-top: 9px;
  }
  .message span {
    position: absolute;
    right: 24px;
    top: 22px;
    color: var(--forest);
    font-size: 24px;
  }
  .message:hover:enabled {
    box-shadow: inset 4px 0 var(--forest);
    background: #eff8ee;
  }
  .message:focus-visible {
    z-index: 1;
  }
  .letter {
    max-width: 840px;
    margin: 26px auto;
    border-top: 4px solid var(--forest);
  }
  .letter h2 {
    margin: 26px 0 14px;
  }
  .letter > p {
    font: 580 clamp(18px, 1.6vw, 23px)/1.34 var(--font);
    color: inherit;
    margin: 26px 0;
    white-space: pre-wrap;
  }
  details {
    border-block: 1px solid var(--rule);
    margin-bottom: 16px;
  }
  summary {
    cursor: pointer;
    padding: 15px 0;
    font-weight: 600;
  }
  .setting {
    justify-content: space-between;
    border-top: 1px solid var(--rule);
    padding: 16px 0;
  }
  .setting > * {
    min-width: 0;
  }
  .setting span {
    color: var(--forest);
  }
  .tasklist .setting:first-child {
    border: 0;
    padding-top: 0;
  }
  .tasklist .setting:last-child {
    padding-bottom: 0;
  }
  .tasklist .setting > div {
    flex: 1 1 340px;
  }
  .tasklist blockquote {
    margin: 16px 0 0;
    padding-left: 16px;
    border-left: 2px solid var(--forest);
    white-space: pre-wrap;
  }
  .tasklist strong {
    font: 580 clamp(18px, 1.6vw, 23px)/1.2 var(--font);
  }
  .tasklist p {
    margin-top: 9px;
    font-size: 14px;
  }
  [data-task="draft"] p {
    color: var(--forest);
  }
  [data-task="cancelled"] {
    color: var(--muted);
  }
  .filters {
    border-bottom: 1px solid var(--rule);
    gap: 3px;
    padding-bottom: 12px;
  }
  .filters button {
    padding: 8px 14px;
  }
  [data-bot] a {
    color: var(--forest);
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    font-weight: 600;
    text-underline-offset: 4px;
  }
  [data-bot] button {
    margin: 4px 4px 4px 0;
  }
  [data-bot] input[inputmode] {
    letter-spacing: 0.18em;
    max-width: 13ch;
    font-variant-numeric: tabular-nums;
  }
  .preferences {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    align-items: start;
  }
  .preferences article {
    margin: 0;
  }
  .preferences .assistant {
    grid-row: 1 / span 3;
  }
  .disconnect {
    background: none;
    border-left: 3px solid var(--forest);
  }
  .grid {
    display: grid;
    gap: 24px;
    grid-template-columns: 1.7fr minmax(290px, 1fr);
  }
  header a {
    order: 1;
    text-decoration: none;
    padding: 11px 22px;
    background: #183925;
    color: white;
    border-radius: 32px;
    font-size: 15px;
    font-weight: 600;
  }
  header a:hover {
    background: var(--forest);
  }
  .policy {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .support {
    display: block;
    color: var(--forest);
    margin: 6px 0;
  }
  .resources {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 20px;
    margin-top: 16px;
  }
  .resources a {
    font-size: 15px;
    color: inherit;
    text-underline-offset: 4px;
  }
  .grid article {
    margin: 0;
    background: #163622;
    color: #f3ffef;
    border: none;
    padding: 21px 24px;
  }
  .grid p {
    color: #dff5e3;
    font-size: 14px;
    margin: 0;
  }
  .grid h2 {
    font: 600 13px system-ui;
    letter-spacing: 0;
    letter-spacing: 0.07em;
    color: #baff98;
  }
  .metrics,
  .prices {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr));
  }
  .metrics {
    grid-template-columns: repeat(4, 1fr);
  }
  .metrics strong,
  .money {
    display: block;
    font: 550 30px var(--font);
    color: #f3ffef;
    font-variant-numeric: tabular-nums;
  }
  .desk {
    display: grid;
    grid-template-columns: minmax(180px, 23%) minmax(0, 1fr);
    gap: 24px;
    margin-top: 24px;
  }
  .desk nav {
    flex-direction: column;
    align-items: stretch;
    gap: 4px;
    position: sticky;
    top: 16px;
    align-self: start;
  }
  .desk nav button {
    text-align: left;
    border-radius: 30px;
  }
  .desk nav [aria-pressed="true"] {
    background: var(--forest);
    color: white;
  }
  .tools > article:first-child {
    margin-top: 0;
  }
  .tools,
  .prices > *,
  .grid > *,
  fieldset {
    min-width: 0;
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0;
  }
  pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    background: #edf4ed;
    padding: 12px;
  }
  footer {
    justify-content: space-between;
    margin-top: 44px;
    padding: 20px 0;
    border-top: 1px solid var(--rule);
    font-size: 13px;
  }
  footer p {
    max-width: 810px;
  }
  .ticket {
    background: none;
    color: var(--forest);
    font: italic 18px var(--font);
    white-space: nowrap;
    flex-shrink: 0;
    padding: 6px;
  }
  dialog {
    max-width: min(420px, 90%);
    border: none;
    background: #bbff98;
    color: #162619;
    padding: 30px;
  }
  dialog strong {
    display: block;
    color: #163622;
    font-size: 80px;
    border-bottom: 2px dashed;
    margin-bottom: 16px;
  }
  dialog p {
    color: inherit;
  }
  dialog::backdrop {
    background: #20140dbb;
  }
  @media (prefers-reduced-motion: no-preference) {
    button {
      transition:
        background 0.2s,
        box-shadow 0.2s;
    }
    .letter,
    .tools,
    .tasklist {
      animation: appear 0.24s ease-out;
    }
    @keyframes appear {
      from {
        transform: translateY(4px);
        opacity: 0.6;
      }
    }
  }
  @media (max-width: 900px) {
    .metrics {
      grid-template-columns: 1fr 1fr;
    }
    .grid {
      gap: 12px;
    }
    .desk {
      gap: 14px;
    }
    .preferences {
      display: block;
    }
    .preferences article {
      margin: 16px 0;
    }
  }
  @media (max-width: 720px) {
    header {
      gap: 6px;
      padding: 10px 4%;
    }
    .brand {
      font-size: 17px;
      gap: 8px;
    }

    header select,
    header button {
      padding: 8px 6px;
      font-size: 13px;
    }
    header button {
      padding-inline: 10px;
    }
    main {
      width: 92%;
      margin-top: 16px;
    }
    .grid,
    .desk {
      display: block;
      margin: 16px 0;
    }
    header a {
      font-size: 14px;
    }
    .grid article {
      padding: 16px;
      margin: 8px 0;
    }
    .grid article:last-child {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }
    .grid article:last-child h2 {
      margin: 0;
    }
    .metrics strong,
    .money {
      font-size: 25px;
    }
    .desk nav {
      position: static;
      flex-direction: row;
      margin-bottom: 15px;
    }
    .desk nav button,
    .primary button,
    .filters button {
      padding: 8px 10px;
      font-size: 14px;
    }
    .desk nav button {
      border: 1px solid var(--rule);
      flex-grow: 1;
      text-align: center;
    }
    .mast {
      min-height: 0;
      margin: 18px 0;
      gap: 5px;
    }
    .mast small,
    .compact small,
    .message small {
      font-size: 11px;
    }
    .mast h1 {
      font-size: clamp(30px, 8.5vw, 44px);
    }

    .primary button {
      padding-inline: 7px;
    }
    .primary {
      gap: 2px;
      padding-bottom: 10px;
    }
    .primary .reload-label {
      display: none;
    }
    .primary .reload {
      margin-left: auto;
      min-width: 40px;
      padding: 4px;
    }
    .compact h2 {
      font-size: 14px;
    }
    .row input {
      flex: 1 1 55%;
      width: 0;
    }
    .row button {
      padding-inline: 14px;
    }
    .message {
      padding: 19px 34px 19px 14px;
    }
    .message span {
      right: 12px;
      top: 16px;
      font-size: 18px;
    }
    footer {
      display: block;
      margin-top: 28px;
    }
    .ticket {
      margin-top: 10px;
    }
  }

  .inbox {
    display: grid;
    grid-template-columns: minmax(0, 37fr) minmax(0, 59fr);
    gap: clamp(20px, 4vw, 70px);
    align-items: start;
  }
  .inbox aside {
    min-width: 0;
  }
  .inbox form {
    gap: 4px;
  }
  .inbox input {
    min-width: 150px;
  }
  .inbox form button {
    font-size: 14px;
    padding: 10px 12px;
  }
  .inbox article {
    margin: 0;
    width: 100%;
    padding: clamp(20px, 4vw, 60px);
    box-shadow: 0 10px 38px #5036130a;
  }
  .inbox h2 {
    font: 580 clamp(27px, 2.7vw, 42px)/1.15 var(--font);
    letter-spacing: -0.03em;
    overflow-wrap: anywhere;
  }
  .inbox .message {
    padding: 18px 34px 18px 12px;
  }
  .inbox .message span {
    right: 10px;
  }
  .inbox .message strong {
    display: -webkit-box;
    line-clamp: 3;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
    font: 500 17px/1.4 var(--font);
  }
  .inbox .message[aria-pressed="true"] {
    background: #e3f5dd;
    box-shadow: inset 4px 0 var(--forest);
  }
  .event {
    border-left: 2px solid var(--forest);
    padding-left: 16px;
    margin: 24px 0;
  }
  .compose {
    padding: 20px;
    background: var(--paper);
    align-items: end;
    border-radius: 20px;
    border: 1px solid var(--rule);
  }
  .compose label {
    flex: 1 1 190px;
  }
  .compose > input {
    flex: 2 1 290px;
    min-width: min(100%, 290px);
  }
  .tasklist blockquote small {
    display: block;
    margin-bottom: 8px;
  }
  [data-decisions] {
    padding: 16px 0 24px;
  }
  [data-decisions] button,
  [data-decisions] a {
    background: transparent;
    color: var(--forest);
    padding: 10px 16px 10px 0;
    margin: 0;
    text-decoration: underline;
    text-underline-offset: 5px;
  }
  .operator .mast h1 {
    font-size: clamp(30px, 3.2vw, 54px);
  }
  .operator .grid {
    grid-template-columns: minmax(0, 2fr) minmax(180px, 1fr);
    gap: 12px;
  }
  .operator .metrics {
    grid-template-columns: repeat(auto-fit, minmax(min(116px, 100%), 1fr));
  }
  .operator .tools article {
    padding: 20px;
  }
  @media (max-width: 850px) {
    .inbox {
      display: block;
    }
    .inbox.selected aside {
      display: none;
    }
    .mast {
      flex-wrap: wrap;
    }
    .add-task {
      padding: 10px 14px;
      font-size: 14px;
    }
  }
  header.overlay {
    position: absolute;
    inset: auto 0 auto;
    z-index: 2;
    border: 0;
    color: white;
    padding: clamp(18px, 3vw, 44px) var(--pad);
  }
  .brand {
    font-weight: 770;
    letter-spacing: -0.06em;
    gap: 6px;
  }
  .brand :global(svg) {
    color: #65b16c;
  }
  .overlay .brand :global(svg) {
    color: #baff98;
  }
  header select {
    cursor: pointer;
    border: none;
    background: transparent;
    color: inherit;
    font-weight: 600;
    font-size: 14px;
    padding: 8px 4px;
  }
  option {
    background: white;
    color: #142118;
  }
  .overlay a {
    background: #baff98;
    color: #142118;
  }
  .overlay a:hover {
    background: #dcffc6;
  }
  main.landing {
    width: 100%;
    margin: 0;
  }
  .landing > [role="status"] {
    position: fixed;
    bottom: 15px;
    left: 5%;
    z-index: 3;
    padding: 10px 20px;
    background: white;
    border-radius: 32px;
  }
  .landing footer {
    margin: 0;
    background: #101a15;
    color: #dfece0;
    padding: 24px var(--pad);
    border: 0;
  }
  .landing .ticket,
  .landing .support {
    color: inherit;
  }
  .policy {
    display: flex;
    align-items: center;
    gap: 12px 22px;
    flex-wrap: wrap;
  }
  .resources {
    margin: 0;
  }
  .resources a {
    font-size: 14px;
  }
  #sign-in {
    border: 0;
    margin: 0;
    padding: 0;
  }
  #sign-in h1 {
    font-size: 32px;
    margin: 6px 0 16px;
  }
  #sign-in button {
    width: 100%;
    margin: 6px 0;
  }
  #sign-in button svg {
    vertical-align: middle;
    margin-right: 8px;
  }
  #sign-in p {
    font-size: 15px;
    margin-bottom: 8px;
  }
  .direct {
    max-width: 460px;
    margin: 8vh auto;
  }
  .direct #sign-in {
    border: 1px solid var(--rule);
    padding: clamp(20px, 4vw, 38px);
  }
  .inbox:not(.selected) {
    grid-template-columns: 1fr;
  }
  .message {
    background: transparent;
  }
  .message[aria-pressed="true"] {
    border-radius: 16px;
  }

  [data-decisions] h2 {
    font-size: 20px;
  }
  @media (max-width: 720px) {
    header.overlay {
      padding-inline: 4%;
      gap: 8px;
    }
    .brand {
      font-size: 18px;
      gap: 4px;
    }
    .brand :global(svg) {
      width: 27px;
    }
    header a {
      padding: 10px 14px;
    }
    .desk nav button {
      border: 0;
      flex-grow: 0;
    }
    .mast h1 {
      font-size: 27px;
    }
  }

  .account {
    border: 1px solid #a2dc90;
    border-radius: 50%;
    width: 44px;
    background: #baff98;
    color: #173620;
    display: grid;
    place-items: center;
    padding: 0;
  }
  #account-panel {
    margin: 0;
    inset: 72px max(4%, (100% - 1260px)/2) auto auto;
    padding: 8px;
    min-width: 195px;
    border: 1px solid var(--rule);
    border-radius: 18px;
    box-shadow: 0 12px 40px #15341b20;
  }
  #account-panel button {
    display: block;
    width: 100%;
    margin: 0;
    text-align: left;
    background: white;
    color: var(--forest);
    border-radius: 12px;
  }
  #account-panel button:hover,
  #account-panel button[aria-pressed="true"] {
    background: #e5efe5;
  }
  .attention {
    display: block;
    background: #e3f5dd;
    color: #173620;
    padding: 16px 20px;
    text-align: left;
    margin-bottom: 20px;
    border-radius: 18px;
    width: 100%;
  }
  .attention span {
    display: block;
    font-size: 13px;
    font-weight: 450;
  }
  [data-invite] {
    border: 0;
    margin: 0;
  }
  [data-invite] summary {
    color: var(--forest);
    padding: 4px 0;
  }
  [data-invite] + h3 {
    margin-top: 24px;
  }
  .primary [data-search] {
    margin-left: auto;
    padding: 8px;
    min-width: 40px;
  }
  .primary [data-search][aria-expanded="true"] {
    background: #e3f5dd;
  }
  .primary .reload {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
  }
  .primary [data-search] + .reload {
    margin-left: 0;
  }
  article.compact {
    border-radius: 0;
  }
  @media (max-width: 350px) {
    .primary button {
      font-size: 13px;
      padding-inline: 5px;
    }
  }
  [data-storage] {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 6px 12px;
    font-size: 0.86rem;
    background: var(--paper);
    padding: 4px 12px;
    border-bottom: 1px solid var(--rule);
  }
  .pilot-link {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    color: #1c4930;
    font-weight: 600;
    text-decoration: underline;
    text-underline-offset: 0.22em;
  }
  .pilot-link:hover {
    text-decoration-thickness: 2px;
  }
  label.reserve {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 0.9rem;
    flex: 1 1 70%;
  }
  label.reserve input {
    width: auto;
    min-width: 18px;
  }
</style>
