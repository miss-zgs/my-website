const { put } = require('@vercel/blob');
const multer = require('multer');
const path = require('path');

const isVercel = process.env.VERCEL === '1';

const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp'];
const MAX_SIZE = 2 * 1024 * 1024;

const storage = multer.memoryStorage();

const upload = multer({
  storage,
  limits: { fileSize: MAX_SIZE },
  fileFilter: (req, file, cb) => {
    if (ALLOWED_TYPES.includes(file.mimetype)) {
      cb(null, true);
    } else {
      cb(new Error('Only JPEG, PNG, GIF, WebP images are allowed'), false);
    }
  }
});

async function uploadAvatar(userId, file) {
  const ext = path.extname(file.originalname) || '.jpg';
  const filename = `avatars/${userId}${ext}`;

  if (isVercel) {
    const blob = await put(filename, file.buffer, {
      access: 'public',
      contentType: file.mimetype
    });
    return { url: blob.url, filename };
  } else {
    const fs = require('fs').promises;
    const uploadDir = path.join(process.cwd(), 'public', 'uploads', 'avatars');
    await fs.mkdir(uploadDir, { recursive: true });
    const filepath = path.join(uploadDir, filename.replace('avatars/', ''));
    await fs.writeFile(filepath, file.buffer);
    return { url: `/uploads/avatars/${path.basename(filepath)}`, filename };
  }
}

module.exports = { upload, uploadAvatar };
