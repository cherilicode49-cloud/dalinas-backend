module.exports = {
  apps: [
    {
      name: 'dalinas-backend',
      cwd: '/home/dalina/backend/dalinas_project',
      script: 'manage.py',
      args: 'runserver 0.0.0.0:1122',
      interpreter: '/home/dalina/backend/envdalina/bin/python',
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
