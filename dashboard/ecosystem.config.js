module.exports = {
  apps: [
    {
      name: 'dashboard',
      script: '.venv/bin/python',
      args: '-m streamlit run Dashboard.py',
      cwd: '/home/lynkit/Desktop/Dashboard',
      interpreter: 'none',
      env: {
        PORT: 8501
      },
      error_file: './logs/dashboard-error.log',
      out_file: './logs/dashboard-out.log',
      log_file: './logs/dashboard-combined.log',
      time: true,
      autorestart: true,
      watch: false,
      max_memory_restart: '1G'
    },
    {
      name: 'admin',
      script: '.venv/bin/python',
      args: '-m streamlit run admin.py',
      cwd: '/home/lynkit/Desktop/Dashboard',
      interpreter: 'none',
      env: {
        PORT: 8502
      },
      error_file: './logs/admin-error.log',
      out_file: './logs/admin-out.log',
      log_file: './logs/admin-combined.log',
      time: true,
      autorestart: true,
      watch: false,
      max_memory_restart: '1G'
    }
  ]
};

