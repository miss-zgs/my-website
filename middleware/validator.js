const { body, validationResult } = require('express-validator');

const handleValidation = (req, res, next) => {
  const errors = validationResult(req);
  if (!errors.isEmpty()) {
    return res.status(400).json({
      error: errors.array().map(e => e.msg).join(', ')
    });
  }
  next();
};

const registerRules = [
  body('username')
    .trim()
    .isLength({ min: 3, max: 30 }).withMessage('用户名长度3-30位')
    .matches(/^[a-zA-Z0-9_]+$/).withMessage('用户名只能包含字母、数字和下划线'),
  body('email')
    .trim()
    .isEmail().withMessage('邮箱格式不正确')
    .normalizeEmail(),
  body('password')
    .isLength({ min: 8 }).withMessage('密码至少8位')
    .matches(/^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)/).withMessage('密码需包含大小写字母和数字'),
  handleValidation
];

const loginRules = [
  body('username')
    .trim()
    .notEmpty().withMessage('请输入用户名或邮箱'),
  body('password')
    .notEmpty().withMessage('请输入密码'),
  handleValidation
];

const forgotPasswordRules = [
  body('email')
    .trim()
    .isEmail().withMessage('邮箱格式不正确')
    .normalizeEmail(),
  handleValidation
];

const resetPasswordRules = [
  body('token')
    .notEmpty().withMessage('Token is required'),
  body('password')
    .isLength({ min: 8 }).withMessage('密码至少8位')
    .matches(/^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)/).withMessage('密码需包含大小写字母和数字'),
  handleValidation
];

module.exports = { registerRules, loginRules, forgotPasswordRules, resetPasswordRules };
