const morgan = require('morgan');

const logger = morgan((tokens, req, res) => {
  const status = res.statusCode;
  const color = status >= 400 ? '\x1b[31m' : status >= 300 ? '\x1b[33m' : '\x1b[32m';
  const reset = '\x1b[0m';

  return [
    color + tokens.method(req, res) + reset,
    tokens.url(req, res),
    tokens.status(req, res),
    tokens['response-time'](req, res) + 'ms',
    req.ip
  ].join(' ');
});

module.exports = logger;
