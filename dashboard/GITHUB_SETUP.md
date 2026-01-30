# GitHub Setup Guide

Follow these steps to upload your Dashboard project to GitHub.

## Step 1: Install Git (if not already installed)

```bash
sudo apt update
sudo apt install git
```

## Step 2: Configure Git (if first time)

```bash
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"
```

## Step 3: Initialize Git Repository

```bash
cd /home/lynkit/Desktop/Dashboard
git init
```

## Step 4: Add All Files

```bash
git add .
```

## Step 5: Create Initial Commit

```bash
git commit -m "Initial commit: Site Monitoring Dashboard"
```

## Step 6: Create GitHub Repository

1. Go to [GitHub.com](https://github.com) and sign in
2. Click the "+" icon in the top right
3. Select "New repository"
4. Name it (e.g., "site-monitoring-dashboard")
5. Choose Public or Private
6. **DO NOT** initialize with README, .gitignore, or license (we already have these)
7. Click "Create repository"

## Step 7: Connect Local Repository to GitHub

GitHub will show you commands. Use these (replace with your actual repository URL):

```bash
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
git branch -M main
git push -u origin main
```

If you're using SSH instead of HTTPS:

```bash
git remote add origin git@github.com:YOUR_USERNAME/YOUR_REPO_NAME.git
git branch -M main
git push -u origin main
```

## Step 8: Verify Upload

Check your GitHub repository page - all files should be visible.

## Important Notes

✅ **Files that are EXCLUDED** (via .gitignore):
- `.env` files (sensitive credentials)
- `*.db` files (database files)
- `camera_images/` directory
- `data/` directory
- `__pycache__/` directories
- `*.log` files
- Virtual environment folders

✅ **Files that ARE INCLUDED**:
- All Python source files
- `requirements.txt`
- `README.md`
- `.gitignore`
- Configuration files (without sensitive data)

## Future Updates

After making changes:

```bash
git add .
git commit -m "Description of changes"
git push
```

## Troubleshooting

### If you get authentication errors:
- Use Personal Access Token instead of password
- Or set up SSH keys for GitHub

### If you need to update .gitignore:
```bash
git rm --cached <file>  # Remove file from git but keep locally
git commit -m "Remove sensitive file"
git push
```

### To check what will be committed:
```bash
git status
```

