import type { Language, DocumentName } from "./public";
export const notices: Record<
  Language,
  Record<DocumentName, [string, string][]>
> = {
  it: {
    support: [
      [
        "Come contattarci",
        "Scrivi in italiano, inglese o russo per assistenza con un invito, l’accesso, una bozza o la chiusura dell’account. Puoi contattarci anche senza un account.",
      ],
      [
        "Quali informazioni inviare",
        "Indica cosa è successo, data, ora e fuso orario. Per problemi di accesso scrivi, se possibile, dall’indirizzo invitato. Non inviare codici, credenziali, numeri completi, dati di pagamento o trascrizioni.",
      ],
      [
        "Hai ricevuto una chiamata?",
        "Le chiamate reali sono disattivate nel pilota. Se qualcuno si presenta come hellofor.me, non comunicare codici o dati finanziari. Puoi segnalarcelo o esercitare i tuoi diritti tramite questa email.",
      ],
    ],
    privacy: [
      [
        "Chi tratta i dati",
        "Il titolare del trattamento è Aleksei Ratnikov, Italia. Per informazioni sul trattamento o richieste relative ai tuoi dati, usa l’indirizzo sopra, anche se non sei iscritto.",
      ],
      [
        "Richiesta di invito",
        "Con il tuo consenso conserviamo email, eventuale preferenza sulle chiamate, lingua, data e versione del consenso fino a 90 giorni per valutare la domanda e contattarti per un invito. Nessuna newsletter. Puoi revocare il consenso e chiedere la cancellazione scrivendo a support@hellofor.me.",
      ],
      [
        "Accesso e servizio",
        "Per gestire l’invito, autenticarti e fornire il servizio richiesto trattiamo email, identificativo di accesso, preferenze, numeri e bozze che inserisci. L’email può provenire da chi ti invita o da Google se scegli questo accesso. Senza un identificativo non puoi accedere all’area privata. La base è l’esecuzione del servizio richiesto o delle misure precontrattuali.",
      ],
      [
        "Sicurezza e assistenza",
        "Indirizzi IP, dati del browser, eventi di accesso e messaggi di assistenza servono a proteggere il servizio, prevenire abusi e rispondere alle richieste. Ci basiamo sul legittimo interesse alla sicurezza e all’assistenza. Non usiamo questi dati per pubblicità o decisioni automatizzate con effetti giuridici.",
      ],
      [
        "Chiamate",
        "Il pilota non effettua né riceve chiamate reali. Le scene sono esempi. Usa solo dati di prova nelle bozze. Prima di attivare la voce sarà necessario informare anche gli interlocutori sul trattamento di audio, trascrizioni e riepiloghi.",
      ],
      [
        "Telegram",
        "Se colleghi il bot, usiamo l’identificativo della chat privata per inviarti tramite Telegram un codice e le notifiche richieste. Di norma inviamo solo un avviso e un link. Il testo del riepilogo è facoltativo. Scollegare il bot nelle impostazioni interrompe gli invii futuri senza eliminare i messaggi già consegnati.",
      ],
      [
        "Fornitori e trasferimenti",
        "Cloudflare gestisce il traffico e la protezione del sito. Google interviene se lo scegli per l’accesso e il servizio di posta può usare Proton per i codici. I fornitori possono trattare dati fuori dallo SEE. Puoi richiedere informazioni sui paesi e sulle garanzie applicabili all’indirizzo sopra.",
      ],
      [
        "Conservazione",
        "Le impostazioni dell’account e le bozze servono finché usi il servizio. Puoi chiedere di cancellarle. La pulizia programmata riguarda i codici email dopo un’ora e i registri di audit dopo 90 giorni. Per le chiamate di prova il periodo configurabile è da 1 a 30 giorni. Le richieste di assistenza si conservano per il tempo necessario a gestirle e tutelare eventuali diritti.",
      ],
      [
        "I tuoi diritti",
        "Puoi chiedere accesso, rettifica, cancellazione, limitazione, portabilità e opporti al trattamento nei casi previsti. Puoi revocare un eventuale consenso senza incidere sul trattamento precedente e presentare reclamo al Garante o all’autorità competente. Potremmo verificare la tua identità.",
      ],
    ],
    terms: [
      [
        "Servizio su invito",
        "hellofor.me è un assistente telefonico in prova, gestito da Aleksei Ratnikov in Italia. Il pilota gratuito consente di gestire le impostazioni e preparare bozze. L’accesso si attiva con invito e verifica. Le chiamate reali sono disabilitate. Le dimostrazioni non costituiscono prenotazioni o impegni.",
      ],
      [
        "Uso corretto",
        "Usa il tuo account e proteggi le credenziali. Inserisci solo dati di prova. Sono vietati impersonificazione, frodi, spam, molestie, uso di dati altrui senza autorizzazione e tentativi di aggirare i controlli.",
      ],
      [
        "Limiti",
        "Non usare il servizio per emergenze o decisioni critiche. Le risposte generate possono contenere errori. Verifica le informazioni importanti. Durante il pilota le funzionalità possono cambiare o essere sospese per manutenzione, sicurezza o abuso.",
      ],
      [
        "Interruzione",
        "Puoi lasciare il pilota in qualsiasi momento contattando l’assistenza. Un’eventuale offerta a pagamento richiederà un’accettazione separata. Restano salvi i diritti inderogabili dei consumatori.",
      ],
    ],
    refunds: [
      [
        "Prezzo del pilota",
        "0 EUR. Non chiediamo carte, non addebitiamo importi e non ci sono abbonamenti o rinnovi automatici. Il pilota non si trasforma automaticamente in un piano a pagamento.",
      ],
      [
        "Come uscire",
        "Scrivi all’assistenza dall’indirizzo associato all’account indicando che desideri chiuderlo. Puoi chiedere anche la cancellazione dei dati. Uscire dalla sessione non chiude l’account. Non ci sono penali.",
      ],
      [
        "Rimborsi e addebiti inattesi",
        "Non ci sono pagamenti del pilota da rimborsare. Se vedi un addebito a nostro nome, contatta subito il tuo prestatore di pagamento e segnalaci data, importo e valuta senza inviare dati della carta. Questa informativa non limita i rimedi previsti dalla legge.",
      ],
    ],
    cookies: [
      [
        "Cookie tecnici",
        "__Host-cs mantiene la sessione per un massimo di 12 ore. __Host-mail collega il codice email al browser per 5 minuti. Se disponibile, __Host-connect protegge il collegamento di un’app per 10 minuti. Sono cookie HTTPS di servizio, non pubblicitari.",
      ],
      [
        "Lingua",
        "Quando scegli la lingua salviamo la preferenza locale nella memoria locale del browser fino a quando la cambi o cancelli i dati del sito. Alla chiusura dell’avviso salviamo notice-v1 finché non cancelli i dati.",
      ],
      [
        "Servizi esterni e scelte",
        "Cloudflare può impostare cookie di sicurezza, in particolare per le aree protette. Google applica le proprie regole sul suo sito di accesso. L’app non integra pubblicità o analisi di marketing. Puoi eliminare o bloccare i cookie nel browser. Il blocco di quelli necessari può impedire l’accesso.",
      ],
    ],
  },
  ru: {
    support: [
      [
        "Чем поможем",
        "Напишите на русском, итальянском или английском, если возник вопрос о приглашении, входе, черновике или закрытии аккаунта. Для обращения не нужно входить в сервис.",
      ],
      [
        "Что указать в письме",
        "Опишите, что произошло, укажите дату, время и часовой пояс. Если не получается войти, по возможности пишите с адреса приглашения. Не присылайте коды, пароли, полные номера телефонов, платёжные данные и расшифровки.",
      ],
      [
        "Вам позвонили?",
        "В пилоте реальные звонки отключены. Если кто-то представился сотрудником hellofor.me, не сообщайте ему коды и финансовые сведения. Сообщить о таком звонке или запросить информацию о своих данных можно по адресу выше.",
      ],
    ],
    privacy: [
      [
        "Кто обрабатывает данные",
        "Оператор персональных данных — Aleksei Ratnikov, Италия. Обратиться по поводу обработки данных можно по адресу выше, даже если у вас нет аккаунта.",
      ],
      [
        "Заявка на приглашение",
        "С вашего согласия храним почту, выбранный тип звонков, язык, дату и версию согласия до 90 дней для оценки спроса и письма о доступе. Рассылок нет. Чтобы отозвать согласие и удалить заявку, напишите на support@hellofor.me.",
      ],
      [
        "Вход и работа с сервисом",
        "Для приглашения, проверки входа и работы кабинета нужны адрес почты, идентификатор входа, ваши настройки, введённые номера и черновики. Адрес может передать пригласивший вас человек или Google, если вы выбрали этот способ входа. Без идентификатора войти в кабинет нельзя. Основание обработки — предоставление запрошенной услуги или действия по вашему запросу до заключения договора.",
      ],
      [
        "Безопасность и поддержка",
        "Для защиты сервиса, предотвращения злоупотреблений и ответа на обращения обрабатываются IP-адрес, сведения о браузере, события входа и переписка. Основание — законный интерес в защите сервиса и оказании поддержки. Мы не используем эти данные для рекламы или автоматического принятия юридически значимых решений.",
      ],
      [
        "Звонки",
        "Пилот не принимает и не совершает реальные звонки. Сюжеты на сайте иллюстративны. В черновиках используйте только тестовые данные. До включения голосовой связи потребуется информировать собеседников об обработке аудио, расшифровок и сводок.",
      ],
      [
        "Telegram",
        "При подключении бота используем идентификатор личного чата для отправки кода и уведомлений через Telegram. Обычно передаём только уведомление со ссылкой. Текст отчёта добавляем по вашему выбору. Отключение в настройках прекращает будущие отправки. Уже доставленные сообщения остаются в чате.",
      ],
      [
        "Поставщики и передача данных",
        "Cloudflare обрабатывает трафик и защищает сайт. Google участвует при выборе входа через Google, а для доставки кодов почтовый сервис может использовать Proton. Поставщики могут обрабатывать данные за пределами Европейской экономической зоны. Запросить сведения о странах и применимых гарантиях можно по адресу выше.",
      ],
      [
        "Сроки хранения",
        "Настройки и черновики нужны на время работы с сервисом. Вы можете запросить их удаление. Плановая очистка охватывает почтовые коды старше часа и журнал аудита старше 90 дней. Для тестовых звонков настраивается срок от 1 до 30 дней. Обращения хранятся на время решения вопроса и защиты возможных правовых требований.",
      ],
      [
        "Ваши права",
        "В предусмотренных законом случаях вы можете запросить доступ, исправление, удаление, ограничение, перенос данных или возразить против обработки. Данное согласие можно отозвать без ущерба для законности предыдущей обработки. Можно пожаловаться в итальянский Garante или другой компетентный надзорный орган. Мы можем попросить подтвердить личность.",
      ],
    ],
    terms: [
      [
        "Доступ по приглашению",
        "hellofor.me — телефонный помощник в режиме тестирования. Пилот ведёт Aleksei Ratnikov, Италия. После приглашения и проверки входа вы можете бесплатно настраивать кабинет и готовить черновики. Реальные звонки отключены. Примеры на сайте не создают бронирований или обязательств.",
      ],
      [
        "Правила использования",
        "Используйте свой аккаунт и защищайте данные для входа. Вводите только тестовые сведения. Запрещены выдача себя за другое лицо, мошенничество, спам, преследование, использование чужих данных без разрешения и обход ограничений.",
      ],
      [
        "Ограничения",
        "Не полагайтесь на сервис в экстренных ситуациях и при критически важных решениях. Ответы ИИ могут содержать ошибки. Проверяйте значимые сведения. Во время пилота функции могут меняться или приостанавливаться для обслуживания, защиты или пресечения нарушений.",
      ],
      [
        "Завершение участия",
        "Вы можете выйти из пилота в любое время через поддержку. Любое будущее платное предложение потребует отдельного согласия. Обязательные права потребителей сохраняются.",
      ],
    ],
    refunds: [
      [
        "Стоимость пилота",
        "0 EUR. Карта не нужна. Списаний, подписок и автоматического продления нет. По завершении пилота платный тариф автоматически не включится.",
      ],
      [
        "Как прекратить участие",
        "Напишите в поддержку с привязанного адреса, что хотите закрыть аккаунт. Можно также запросить удаление данных. Выход из сеанса не закрывает аккаунт. Штрафов за отмену нет.",
      ],
      [
        "Возвраты и неожиданные списания",
        "Пилот бесплатный, поэтому платежей к возврату нет. Если видите списание от нашего имени, сразу обратитесь в банк и сообщите нам дату, сумму и валюту без реквизитов карты. Эта политика не ограничивает предусмотренные законом способы защиты ваших прав.",
      ],
    ],
    cookies: [
      [
        "Технические cookies",
        "__Host-cs поддерживает сеанс до 12 часов. __Host-mail связывает код из письма с браузером на 5 минут. Если подключение внешних приложений доступно, __Host-connect защищает его в течение 10 минут. Эти cookies передаются по HTTPS и не служат для рекламы.",
      ],
      [
        "Язык",
        "Когда вы выбираете язык, браузер сохраняет настройку locale в локальном хранилище, пока вы не измените её или не удалите данные сайта. Закрытие уведомления сохраняется там же как notice-v1 до удаления данных.",
      ],
      [
        "Внешние сервисы и ваш выбор",
        "Cloudflare может установить защитные cookies, в частности при доступе к закрытым разделам. На странице входа Google действуют его правила. В приложении нет рекламных и маркетинговых трекеров. В браузере можно удалить или запретить cookies. Блокировка необходимых cookies может помешать входу.",
      ],
    ],
  },
  en: {
    support: [
      [
        "Contact us",
        "Email us in English, Italian or Russian for help with an invitation, sign-in, a draft or closing your account. You do not need an account to contact support.",
      ],
      [
        "What to include",
        "Describe what happened and include the date, time and time zone. For sign-in issues, use the invited email address if possible. Do not send codes, passwords, full phone numbers, payment details or transcripts.",
      ],
      [
        "Received a call?",
        "Real calls are disabled in this pilot. If someone claims to represent hellofor.me, do not disclose codes or financial information. You can report the call or exercise your privacy rights using the address above.",
      ],
    ],
    privacy: [
      [
        "Who handles your data",
        "Aleksei Ratnikov, Italy, is the data controller for hellofor.me. Use the email above for privacy questions and requests, even if you have no account.",
      ],
      [
        "Invitation requests",
        "With your consent we keep your email, optional call preference, language, date and consent version for up to 90 days to gauge demand and contact you about access. No newsletter. You can withdraw consent and request deletion at support@hellofor.me.",
      ],
      [
        "Access and service",
        "To manage invitations, verify sign-in and provide the requested service, we process your email, sign-in identifier, preferences, numbers you enter and drafts. Your inviter or Google, if selected, may supply your email. Access to the private workspace requires an identifier. We rely on performance of the requested service or steps taken at your request before a contract.",
      ],
      [
        "Security and support",
        "We process IP addresses, browser information, access events and correspondence to secure the service, prevent abuse and respond to requests. We rely on our legitimate interests in security and support. We do not use this information for advertising or automated decisions with legal effects.",
      ],
      [
        "Calls",
        "The pilot does not make or receive real calls. Scenes on the site are illustrative. Use test data in drafts. Before voice calling is enabled, other participants will also need information about processing audio, transcripts and summaries.",
      ],
      [
        "Telegram",
        "When you connect the bot, we use your private chat ID to send a code and requested notifications through Telegram. By default we send an alert and a link. Including report text is optional. Disconnecting in settings stops future sends. Previously delivered messages remain in the chat.",
      ],
      [
        "Providers and transfers",
        "Cloudflare handles traffic and site security. Google participates if you select Google sign-in. Email delivery may use Proton for codes. Providers may process data outside the European Economic Area. Contact us for details about destinations and applicable safeguards.",
      ],
      [
        "Retention",
        "Account settings and drafts are needed while you use the service. You can request deletion. Scheduled cleanup covers email codes older than one hour and audit records older than 90 days. Test call retention is configurable from 1 to 30 days. Support requests are retained as needed to resolve the matter and address legal claims.",
      ],
      [
        "Your rights",
        "Where applicable, you can request access, correction, erasure, restriction or portability and object to processing. You can withdraw any consent without affecting prior lawful processing and complain to Italy’s Garante or another competent supervisory authority. We may need to verify your identity.",
      ],
    ],
    terms: [
      [
        "Invitation-only service",
        "hellofor.me is a trial telephone assistant operated by Aleksei Ratnikov in Italy. The free pilot lets you manage settings and prepare drafts after invitation and verification. Real calls are disabled. Demonstrations do not create reservations or commitments.",
      ],
      [
        "Acceptable use",
        "Use your own account, protect your credentials and enter test data only. Do not impersonate others, commit fraud, send spam, harass people, use third-party data without permission or bypass controls.",
      ],
      [
        "Limitations",
        "Do not rely on the service for emergencies or critical decisions. AI responses can contain errors. Verify important information. Features may change or be suspended during the pilot for maintenance, security or abuse prevention.",
      ],
      [
        "Leaving",
        "You can leave at any time by contacting support. Any future paid offer will require separate acceptance. Mandatory consumer rights remain unaffected.",
      ],
    ],
    refunds: [
      [
        "Pilot price",
        "0 EUR. No card is required. There are no charges, subscriptions or automatic renewals. The pilot will not automatically convert to a paid plan.",
      ],
      [
        "How to cancel",
        "Email support from your linked address and ask to close your account. You may also request deletion of your data. Signing out does not close the account. There is no cancellation fee.",
      ],
      [
        "Refunds and unexpected charges",
        "There are no pilot payments to refund. If you see a charge in our name, contact your payment provider immediately and report the date, amount and currency to us without sending card details. This policy does not limit statutory remedies.",
      ],
    ],
    cookies: [
      [
        "Necessary cookies",
        "__Host-cs keeps you signed in for up to 12 hours. __Host-mail links an email code to your browser for 5 minutes. Where available, __Host-connect protects an app connection for 10 minutes. These cookies use HTTPS and serve no advertising purpose.",
      ],
      [
        "Language",
        "When you choose a language, your browser saves the locale preference in local storage until you change it or clear site data. Dismissing the notice saves notice-v1 there until you clear site data.",
      ],
      [
        "External services and choices",
        "Cloudflare may set security cookies, especially in protected areas. Google applies its own rules on its sign-in page. The application does not include advertising or marketing trackers. You can delete or block cookies in your browser. Blocking essential cookies may prevent sign-in.",
      ],
    ],
  },
};
