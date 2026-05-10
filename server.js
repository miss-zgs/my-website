require('dotenv').config();

const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const path = require('path');

const { generalLimiter, authLimiter, uploadLimiter } = require('./middleware/rateLimiter');
const { registerRules, loginRules, forgotPasswordRules, resetPasswordRules } = require('./middleware/validator');
const { errorHandler, notFound } = require('./middleware/errorHandler');
const logger = require('./lib/logger');
const storage = require('./lib/storage');
const { sendVerificationEmail, sendPasswordResetEmail } = require('./lib/email');
const { upload, uploadAvatar } = require('./lib/upload');

const jwt = require('jsonwebtoken');
const bcrypt = require('bcryptjs');
const crypto = require('crypto');

const app = express();
const PORT = process.env.PORT || 3000;
const JWT_SECRET = process.env.JWT_SECRET;

if (!JWT_SECRET || JWT_SECRET.length < 32) {
  console.error('JWT_SECRET must be set and at least 32 characters long');
  process.exit(1);
}

// Middleware
app.use(helmet({
  contentSecurityPolicy: false,
  crossOriginEmbedderPolicy: false
}));
app.use(cors({
  origin: process.env.CORS_ORIGIN || 'http://localhost:3000',
  credentials: true
}));
app.use(express.json());
app.use(logger);
app.use(generalLimiter);

// Static files
app.use(express.static(path.join(__dirname, 'public')));

// Health check
app.get('/api/health', (req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// Register
app.post('/api/register', authLimiter, registerRules, async (req, res, next) => {
  try {
    const { username, email, password } = req.body;

    const existingUser = await storage.findByUsername(username);
    if (existingUser) {
      return res.status(400).json({ error: 'Username already exists' });
    }

    const existingEmail = await storage.findByEmail(email);
    if (existingEmail) {
      return res.status(400).json({ error: 'Email already registered' });
    }

    const hashedPassword = await bcrypt.hash(password, 12);
    const user = await storage.createUser({
      username,
      email,
      password: hashedPassword,
      avatar: null,
      bio: ''
    });

    const code = crypto.randomInt(100000, 999999).toString();
    await storage.setVerificationCode(email, code);

    await sendVerificationEmail(email, code, username);

    res.json({
      message: 'Registration successful! Please check your email.',
      user: { id: user.id, username, email }
    });
  } catch (error) {
    next(error);
  }
});

// Verify email
app.post('/api/verify-email', async (req, res, next) => {
  try {
    const { email, code } = req.body;

    if (!email || !code) {
      return res.status(400).json({ error: 'Email and code are required' });
    }

    const stored = await storage.getVerificationCode(email);
    if (!stored) {
      return res.status(400).json({ error: 'No verification code found' });
    }

    if (Date.now() > stored.expiresAt) {
      await storage.deleteVerificationCode(email);
      return res.status(400).json({ error: 'Code expired' });
    }

    if (stored.code !== code) {
      return res.status(400).json({ error: 'Invalid code' });
    }

    const user = await storage.findByEmail(email);
    if (user) {
      await storage.updateUser(user.id, { verified: true });
    }

    await storage.deleteVerificationCode(email);

    res.json({ message: 'Email verified successfully' });
  } catch (error) {
    next(error);
  }
});

// Login
app.post('/api/login', authLimiter, loginRules, async (req, res, next) => {
  try {
    const { username, password } = req.body;

    const user = await storage.findByUsername(username) || await storage.findByEmail(username);

    if (!user) {
      return res.status(400).json({ error: 'Invalid credentials' });
    }

    const isValid = await bcrypt.compare(password, user.password);
    if (!isValid) {
      return res.status(400).json({ error: 'Invalid credentials' });
    }

    const token = jwt.sign(
      { id: user.id, username: user.username, email: user.email },
      JWT_SECRET,
      { expiresIn: '7d' }
    );

    res.json({
      message: 'Login successful',
      token,
      user: {
        id: user.id,
        username: user.username,
        email: user.email,
        avatar: user.avatar,
        bio: user.bio,
        verified: user.verified
      }
    });
  } catch (error) {
    next(error);
  }
});

// Auth middleware
const authenticate = (req, res, next) => {
  const token = req.headers.authorization?.replace('Bearer ', '');
  if (!token) {
    return res.status(401).json({ error: 'Not authenticated' });
  }

  try {
    req.user = jwt.verify(token, JWT_SECRET);
    next();
  } catch {
    res.status(401).json({ error: 'Invalid token' });
  }
};

// Get current user
app.get('/api/me', authenticate, async (req, res, next) => {
  try {
    const user = await storage.findById(req.user.id);
    if (!user) {
      return res.status(404).json({ error: 'User not found' });
    }
    res.json({
      user: {
        id: user.id,
        username: user.username,
        email: user.email,
        avatar: user.avatar,
        bio: user.bio,
        verified: user.verified,
        createdAt: user.createdAt
      }
    });
  } catch (error) {
    next(error);
  }
});

// Update profile
app.put('/api/profile', authenticate, async (req, res, next) => {
  try {
    const { bio } = req.body;
    const updates = {};
    if (bio !== undefined) updates.bio = bio;

    const user = await storage.updateUser(req.user.id, updates);
    if (!user) {
      return res.status(404).json({ error: 'User not found' });
    }

    res.json({
      message: 'Profile updated',
      user: { id: user.id, username: user.username, email: user.email, bio: user.bio }
    });
  } catch (error) {
    next(error);
  }
});

// Upload avatar
app.post('/api/avatar', authenticate, uploadLimiter, upload.single('avatar'), async (req, res, next) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: 'No file uploaded' });
    }

    const { url } = await uploadAvatar(req.user.id, req.file);
    await storage.updateUser(req.user.id, { avatar: url });

    res.json({ message: 'Avatar uploaded', avatar: url });
  } catch (error) {
    next(error);
  }
});

// Forgot password
app.post('/api/forgot-password', authLimiter, forgotPasswordRules, async (req, res, next) => {
  try {
    const { email } = req.body;

    const user = await storage.findByEmail(email);
    if (!user) {
      return res.json({ message: 'If email exists, a reset link has been sent' });
    }

    const token = crypto.randomBytes(32).toString('hex');
    await storage.setResetToken(email, token);

    await sendPasswordResetEmail(email, token, user.username);

    res.json({ message: 'If email exists, a reset link has been sent' });
  } catch (error) {
    next(error);
  }
});

// Reset password
app.post('/api/reset-password', authLimiter, resetPasswordRules, async (req, res, next) => {
  try {
    const { token, password } = req.body;

    const data = await storage.getResetToken(token);
    if (!data || Date.now() > data.expiresAt) {
      return res.status(400).json({ error: 'Invalid or expired token' });
    }

    const user = await storage.findByEmail(data.email);
    if (user) {
      const hashedPassword = await bcrypt.hash(password, 12);
      await storage.updateUser(user.id, { password: hashedPassword });
    }

    await storage.deleteResetToken(token);

    res.json({ message: 'Password reset successful' });
  } catch (error) {
    next(error);
  }
});

// SPA fallback
app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

// Error handling
app.use(notFound);
app.use(errorHandler);

// Start server (local development)
if (process.env.VERCEL !== '1') {
  app.listen(PORT, async () => {
    await storage.init();
    console.log(`Server running on http://localhost:${PORT}`);
  });
}

module.exports = app;
