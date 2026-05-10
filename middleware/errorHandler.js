const errorHandler = (err, req, res, next) => {
  console.error('[Error]', {
    timestamp: new Date().toISOString(),
    method: req.method,
    url: req.url,
    ip: req.ip,
    error: err.message,
    stack: process.env.NODE_ENV === 'development' ? err.stack : undefined
  });

  if (res.headersSent) {
    return next(err);
  }

  const status = err.status || err.statusCode || 500;

  res.status(status).json({
    error: process.env.NODE_ENV === 'development' ? err.message : 'Internal Server Error'
  });
};

const notFound = (req, res) => {
  res.status(404).json({ error: 'Not found' });
};

module.exports = { errorHandler, notFound };
