module.exports = {
  apps: [
    {
      name: 'dalinas-backend',
      cwd: __dirname,
      script: 'manage.py',
      args: 'runserver 0.0.0.0:1122',
      interpreter: '../envdalina/bin/python',
      autorestart: true,
      watch: false,
      max_memory_restart: '512M',
      env: {
        DJANGO_SETTINGS_MODULE: 'dalinas_project.settings',
        PYTHONUNBUFFERED: '1',
      },
    },
  ],
};
