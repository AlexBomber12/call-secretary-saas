FROM alpine:3.21
RUN apk add --no-cache python3 py3-yaml tzdata asterisk espeak-ng && python3 -c 'import audioop'
