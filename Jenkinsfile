pipeline {
  agent { label 'docker-azure' }
  options { timestamps(); disableConcurrentBuilds(); timeout(time: 30, unit: 'MINUTES') }
  parameters {
    booleanParam(name: 'DEMO_FAIL_TEST', defaultValue: false, description: 'Controlled failed-test demonstration; no image is published.')
    string(name: 'DOCKERHUB_NAMESPACE', defaultValue: 'irfanullah312', description: 'Docker Hub username')
    string(name: 'RESOURCE_GROUP', defaultValue: 'rg-irfan-taskflow-devops', description: 'Same Azure resource group as GitHub Actions')
    string(name: 'WEBAPP_NAME', defaultValue: 'irfan-taskflow-312-a884', description: 'Same App Service as GitHub Actions')
  }
  triggers { pollSCM('H/5 * * * *') }
  environment {
    AZURE_RESOURCE_GROUP = "${params.RESOURCE_GROUP}"
    AZURE_WEBAPP_NAME = "${params.WEBAPP_NAME}"
    DEPLOYED_BY = 'jenkins'
  }
  stages {
    stage('Source Code Checkout') {
      steps {
        checkout scm
        script {
          env.RELEASE = "jenkins-${sh(script: 'git rev-parse HEAD', returnStdout: true).trim()}-${env.BUILD_NUMBER}"
          env.IMAGE = "${params.DOCKERHUB_NAMESPACE}/taskflow:${env.RELEASE}"
        }
      }
    }
    stage('Dependency Installation') {
      steps { sh 'python3 -m venv .venv && .venv/bin/pip install -r requirements.txt' }
    }
    stage('Build') {
      steps { sh '.venv/bin/python -m compileall -q app.py wsgi.py scripts tests' }
    }
    stage('Testing') {
      steps {
        script {
          withEnv(["DEMO_FAIL_TEST=${params.DEMO_FAIL_TEST ? '1' : '0'}"]) {
            sh '.venv/bin/python -m unittest discover -s tests -v'
          }
        }
      }
    }
    stage('Docker Build') {
      steps { sh 'docker build -t "$IMAGE" .' }
    }
    stage('Container Smoke Test') {
      steps {
        sh '''
          set -eu
          set +x
          export DOCKER_CONFIG=$(mktemp -d)
          trap 'docker rm -f "taskflow-ci-$BUILD_NUMBER" >/dev/null 2>&1 || true; rm -rf "$DOCKER_CONFIG"' EXIT
          export ADMIN_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')
          export SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
          docker run -d --name "taskflow-ci-$BUILD_NUMBER" -p 127.0.0.1::8000 -e ADMIN_PASSWORD -e SECRET_KEY -e APP_VERSION="$RELEASE" "$IMAGE"
          PORT=$(docker port "taskflow-ci-$BUILD_NUMBER" 8000/tcp | head -1 | cut -d: -f2)
          .venv/bin/python scripts/verify.py "http://127.0.0.1:$PORT" --version "$RELEASE" --attempts 20 --delay 2
          docker logs "taskflow-ci-$BUILD_NUMBER"
          docker inspect --format '{{.State.Status}}' "taskflow-ci-$BUILD_NUMBER"
        '''
      }
    }
    stage('Image Publishing') {
      when { expression { env.BRANCH_NAME == 'main' || env.GIT_BRANCH in ['origin/main', 'main'] } }
      steps {
        withCredentials([usernamePassword(credentialsId: 'dockerhub', usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_TOKEN')]) {
          sh '''
            set +x
            export DOCKER_CONFIG=$(mktemp -d)
            trap 'docker logout >/dev/null 2>&1 || true; rm -rf "$DOCKER_CONFIG"' EXIT
            printf '%s' "$DOCKER_TOKEN" | docker login -u "$DOCKER_USER" --password-stdin
            docker push "$IMAGE"
          '''
        }
      }
    }
    stage('Deployment') {
      when { expression { env.BRANCH_NAME == 'main' || env.GIT_BRANCH in ['origin/main', 'main'] } }
      steps {
        // Recommended: Azure VM agent with a managed identity scoped to this web app.
        sh 'az login --identity --output none && PATH="$WORKSPACE/.venv/bin:$PATH" bash scripts/deploy.sh'
      }
    }
    stage('Verification') {
      when { expression { env.BRANCH_NAME == 'main' || env.GIT_BRANCH in ['origin/main', 'main'] } }
      steps {
        sh '''
          HOST=$(az webapp show -g "$AZURE_RESOURCE_GROUP" -n "$AZURE_WEBAPP_NAME" --query defaultHostName -o tsv)
          .venv/bin/python scripts/verify.py "https://$HOST" --version "$RELEASE" --attempts 3 --delay 5
        '''
      }
    }
  }
  post { always { echo 'See console logs for exact release, test results and verification. Never archive credentials.' } }
}
