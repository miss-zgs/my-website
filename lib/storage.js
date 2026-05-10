const { kv } = require('@vercel/kv');
const fs = require('fs').promises;
const path = require('path');

const isVercel = process.env.VERCEL === '1';

class Storage {
  constructor() {
    this.users = [];
    this.verifications = new Map();
    this.initialized = false;
  }

  async init() {
    if (this.initialized) return;

    if (isVercel) {
      try {
        const data = await kv.get('users');
        this.users = data || [];
      } catch (error) {
        console.error('KV init error:', error.message);
        this.users = [];
      }
    } else {
      const USERS_FILE = path.join(process.cwd(), 'users.json');
      try {
        const data = await fs.readFile(USERS_FILE, 'utf-8');
        this.users = JSON.parse(data);
      } catch {
        this.users = [];
        await this.persistLocal();
      }
    }
    this.initialized = true;
  }

  async persistLocal() {
    if (!isVercel) {
      const USERS_FILE = path.join(process.cwd(), 'users.json');
      await fs.writeFile(USERS_FILE, JSON.stringify(this.users, null, 2));
    }
  }

  async saveUsers() {
    if (isVercel) {
      await kv.set('users', this.users);
    } else {
      await this.persistLocal();
    }
  }

  async getUsers() {
    await this.init();
    return this.users;
  }

  async findByUsername(username) {
    await this.init();
    return this.users.find(u => u.username === username);
  }

  async findByEmail(email) {
    await this.init();
    return this.users.find(u => u.email === email);
  }

  async findById(id) {
    await this.init();
    return this.users.find(u => u.id === id);
  }

  async createUser(userData) {
    await this.init();
    const newUser = {
      id: Date.now().toString(),
      ...userData,
      createdAt: new Date().toISOString(),
      verified: false
    };
    this.users.push(newUser);
    await this.saveUsers();
    return newUser;
  }

  async updateUser(id, updates) {
    await this.init();
    const index = this.users.findIndex(u => u.id === id);
    if (index === -1) return null;
    this.users[index] = { ...this.users[index], ...updates };
    await this.saveUsers();
    return this.users[index];
  }

  async setVerificationCode(email, code) {
    const expiresAt = Date.now() + 30 * 60 * 1000;
    if (isVercel) {
      await kv.set(`verify:${email}`, { code, expiresAt });
    } else {
      this.verifications.set(email, { code, expiresAt });
    }
  }

  async getVerificationCode(email) {
    if (isVercel) {
      return await kv.get(`verify:${email}`);
    }
    return this.verifications.get(email);
  }

  async deleteVerificationCode(email) {
    if (isVercel) {
      await kv.del(`verify:${email}`);
    } else {
      this.verifications.delete(email);
    }
  }

  async setResetToken(email, token) {
    const expiresAt = Date.now() + 60 * 60 * 1000;
    if (isVercel) {
      await kv.set(`reset:${token}`, { email, expiresAt });
    } else {
      this.verifications.set(`reset:${token}`, { email, expiresAt });
    }
  }

  async getResetToken(token) {
    if (isVercel) {
      return await kv.get(`reset:${token}`);
    }
    return this.verifications.get(`reset:${token}`);
  }

  async deleteResetToken(token) {
    if (isVercel) {
      await kv.del(`reset:${token}`);
    } else {
      this.verifications.delete(`reset:${token}`);
    }
  }
}

module.exports = new Storage();
