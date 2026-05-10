const { Resend } = require('resend');

const resend = process.env.RESEND_API_KEY ? new Resend(process.env.RESEND_API_KEY) : null;

const FROM_EMAIL = process.env.RESEND_FROM_EMAIL || 'noreply@example.com';
const FROM_NAME = process.env.RESEND_FROM_NAME || 'My Website';
const APP_URL = process.env.APP_URL || 'http://localhost:3000';

async function sendVerificationEmail(email, code, username) {
  if (!resend) {
    console.log(`[DEV] Verification code for ${email}: ${code}`);
    return { success: true, dev: true };
  }

  try {
    await resend.emails.send({
      from: `${FROM_NAME} <${FROM_EMAIL}>`,
      to: email,
      subject: `Verify your email - ${FROM_NAME}`,
      html: `
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="UTF-8">
          <style>
            body { font-family: -apple-system, sans-serif; background: #f5f5f5; padding: 20px; }
            .container { max-width: 400px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }
            .logo { text-align: center; font-size: 48px; margin-bottom: 20px; }
            h1 { color: #333; text-align: center; font-size: 24px; margin-bottom: 10px; }
            p { color: #666; text-align: center; line-height: 1.6; }
            .code { background: linear-gradient(135deg, #667eea, #764ba2); color: white; padding: 15px; text-align: center; border-radius: 8px; font-size: 24px; font-weight: bold; letter-spacing: 4px; margin: 20px 0; }
            .footer { text-align: center; color: #999; font-size: 12px; margin-top: 20px; }
          </style>
        </head>
        <body>
          <div class="container">
            <div class="logo">✉️</div>
            <h1>Welcome, ${username}!</h1>
            <p>Thank you for registering. Please use the code below to verify your email:</p>
            <div class="code">${code}</div>
            <p>This code will expire in 30 minutes.</p>
            <div class="footer">If you didn't create this account, please ignore this email.</div>
          </div>
        </body>
        </html>
      `
    });
    return { success: true };
  } catch (error) {
    console.error('Email send error:', error.message);
    return { success: false, error: error.message };
  }
}

async function sendPasswordResetEmail(email, token, username) {
  if (!resend) {
    const resetLink = `${APP_URL}/reset-password?token=${token}`;
    console.log(`[DEV] Password reset for ${email}: ${resetLink}`);
    return { success: true, dev: true };
  }

  const resetLink = `${APP_URL}/reset-password?token=${token}`;

  try {
    await resend.emails.send({
      from: `${FROM_NAME} <${FROM_EMAIL}>`,
      to: email,
      subject: `Password Reset - ${FROM_NAME}`,
      html: `
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="UTF-8">
          <style>
            body { font-family: -apple-system, sans-serif; background: #f5f5f5; padding: 20px; }
            .container { max-width: 400px; margin: 0 auto; background: white; border-radius: 12px; padding: 30px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }
            .logo { text-align: center; font-size: 48px; margin-bottom: 20px; }
            h1 { color: #333; text-align: center; font-size: 24px; margin-bottom: 10px; }
            p { color: #666; text-align: center; line-height: 1.6; }
            .btn { display: block; background: linear-gradient(135deg, #667eea, #764ba2); color: white; text-align: center; padding: 15px; border-radius: 8px; text-decoration: none; font-weight: bold; margin: 20px 0; }
            .footer { text-align: center; color: #999; font-size: 12px; margin-top: 20px; }
          </style>
        </head>
        <body>
          <div class="container">
            <div class="logo">🔐</div>
            <h1>Password Reset</h1>
            <p>Hi ${username}, you requested a password reset.</p>
            <a href="${resetLink}" class="btn">Reset Password</a>
            <p>This link will expire in 1 hour.</p>
            <div class="footer">If you didn't request this, please ignore this email.</div>
          </div>
        </body>
        </html>
      `
    });
    return { success: true };
  } catch (error) {
    console.error('Email send error:', error.message);
    return { success: false, error: error.message };
  }
}

module.exports = { sendVerificationEmail, sendPasswordResetEmail };
