# Ehiweb incoming service

One dedicated Italian geographic line, its current direct assignment and the signed-in operator. No default recipient, outbound dialplan, public SIP port, host networking, call simulation or other telephony project. The line starts off. A successful authenticated enable creates a revision. Only a confirmed registration of that same revision and assignment can survive a controller restart. Withdrawal fences admission at commit, drains a current call, withdraws the contact and stays off across restart. Rejected credentials require operator intervention. Media and reports require separate sockets. Telegram remains optional, with its own verified binding, revocation and ambiguous delivery rules.

Use the provider's enforced spend policy for this installation. Keep concurrency control, receipts, one permit per session/role, bounded call duration and metering. Do not equate an internal estimate in euros to a provider invoice. Legacy installations retain their existing admission policies.

## Executable acceptance

- python3 -B checks/test_continuous.py checks the real deployment overlay chain, rollback and hostile inputs without a provider.
- python3 -B checks/pilot_runtime.py --continuous uses a disposable registrar, two synthetic sessions through Asterisk, a model peer and a Telegram peer. Require a second confirmed registration after restart, renewal, a fenced in-call stop, private browser results, no second delivery after an ambiguous acknowledgement and no registration after disabled restart.
- Real carrier NAT, media, provider billing and external notifications are separate live observations.

## Установка на SERVER

Этот переход рассчитан на уже установленный Telegram v1, выключенный шлюз и пустую историю. Для другого состояния требуется отдельное обновление. Сначала сверьте хеш архива GitHub и распакуйте в закрытый каталог /opt/cs-operator/continuous-v1/src с владельцем root. Скрипт проверяет имя сервера, текущие контейнеры, наличие подтверждённого Telegram у того же оператора и попытку тестовой отправки. Убедитесь, что тестовое сообщение пришло.

1. В SSH выполните `sudo python3 -IBu /opt/cs-operator/continuous-v1/src/deploy/server/continuous.py prepare`. Дважды введите номер Ehiweb, включая +39 и начальный ноль. Если в каталоге keys нет закрытого файла model-key, потребуется проектный ключ OpenAI. Параметры SIP, почты и Telegram уже настроены. Ввод номера и ключа скрыт. Лабораторные ключи автоматически не переносятся.
2. Запустите установку с помощью `sudo systemd-run --unit=hello-continuous-v1 --collect --wait --working-directory=/opt/cs-operator/continuous-v1 /usr/bin/python3 -IBu /opt/cs-operator/continuous-v1/src/deploy/server/continuous.py install`. Сборка идёт при работающем сайте. Во время замены приложения возможен перерыв. При потере связи смотрите `sudo journalctl -u hello-continuous-v1.service -o cat --no-pager -n 25`. Не запускайте установку повторно при наличии recovery.json.
3. Только после READY откройте [управление линией](https://hellofor.me/pilot). Проверьте голосовую службу и режим уведомлений своего кабинета. В Настройках → Telegram можно оставить только уведомление, получать тексты или отключить доставку. Если изменили выбор, обновите страницу линии.
4. «Включить входящие» → «Подтвердить» разрешает постоянную регистрацию и реальные платные обращения к моделям при входящих звонках. До этого действия АТС выключена. Решение принимает владелец. Подтверждение регистрации показывает состояние Asterisk. Для проверки внешнего маршрута, NAT, двустороннего звука и отчёта нужен отдельный реальный звонок. Приложение не совершает исходящих звонков.
5. «Отключить входящие» → «Подтвердить» сразу закрывает приём. Дождитесь окончания разговора и состояния «Входящие выключены». После перезапуска приём остаётся выключенным. При потере голосового процесса подтверждённая линия снимает регистрацию и автоматически восстанавливает её после возвращения службы. Отказ регистрации или потеря назначения требуют проверки перед новым включением. При сообщении о неподтверждённой доставке проверьте историю кабинета. Повторно отправлять отчёт автоматически нельзя.

## Учёт и возврат версии

Режим provider делегирует предел расходов проекту OpenAI. Проверьте [Enforce a hard limit](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform). Порог уведомления сам по себе запросы не останавливает. Показания в кабинете до сверки со счетами являются оценкой. Старые профили сохраняют свои ограничения. Длительность одного соединения ограничена 245 секундами.

Для возврата к серверному профилю Telegram v1 отключите входящие и дождитесь завершения заданий. Выполните `sudo python3 -IBu /opt/cs-operator/continuous-v1/src/deploy/server/continuous.py rollback`. Вернутся сохранённые образы без пересборки, прежние настройки запуска и запрет управления через старый прокси. PostgreSQL, привязка, журнал расходов, отчёты и неопределённые квитанции сохраняются. Повторная установка поверх записанных звонков запрещена. Если состояние расходится с журналом установки, остановитесь и проверьте конкретный сбой. Не удаляйте тома.

## Scope of verification

The isolated scenario exercises the owner workspace and a second unrelated login. It uses two local call legs, PCMU and PCMA, one active call during withdrawal, an exhausted synthetic quota after both attempts, real authentication and synthetic external peers. The additional fallback test replaces the running profile with the closed build configuration on the same disposable database. It cannot verify SERVER image identities, carrier headers, UDP reachability, actual key permissions at the provider or Cloudflare Access. The installer checks the existing release and access boundary before allowing activation. A separate local review covered proxy forwarding, restart dependencies, loss of voice readiness, queued deliveries and interrupted container replacement.
