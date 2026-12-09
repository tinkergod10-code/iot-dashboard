pipeline {
    agent any

    // Detect new commits on GitHub:
    //  - githubPush(): instant, if a GitHub webhook points to http://<jenkins>/github-webhook/
    //  - pollSCM: fallback every 2 minutes (works even when Jenkins is not reachable from the internet)
    triggers {
        githubPush()
        pollSCM('H/2 * * * *')
    }

    environment {
        IMAGE     = 'iot-dashboard'
        CONTAINER = 'iot-dashboard'
        APP_PORT  = '5000'
        MQTT_HOST = '192.168.232.253'
        PY_IMAGE  = 'python:3.12-slim'
    }

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    stages {
        stage('1. Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
            }
        }

        stage('2. Syntax check') {
            steps {
                sh '''
                  docker run --rm -v "$WORKSPACE":/src -w /src $PY_IMAGE \
                    python -m compileall -q app tests tools run.py
                '''
            }
        }

        stage('3. Unit tests') {
            steps {
                // Tests run in a throwaway container: no Arduino, no broker needed.
                sh '''
                  docker run --rm -v "$WORKSPACE":/src -w /src $PY_IMAGE sh -c \
                    "pip install -q -r requirements-dev.txt && python -m pytest -v --junitxml=test-results.xml"
                '''
            }
            post {
                always { junit allowEmptyResults: true, testResults: 'test-results.xml' }
            }
        }

        stage('4. Build Docker image') {
            steps {
                sh 'docker build -t $IMAGE:$BUILD_NUMBER -t $IMAGE:latest .'
            }
        }

        stage('5. Deploy') {
            steps {
                sh '''
                  docker rm -f $CONTAINER 2>/dev/null || true
                  docker run -d --name $CONTAINER --restart unless-stopped \
                    -p $APP_PORT:5000 -e MQTT_HOST=$MQTT_HOST \
                    $IMAGE:$BUILD_NUMBER
                '''
            }
        }

        stage('6. Verify') {
            steps {
                sh '''
                  for i in $(seq 1 20); do
                    if docker exec $CONTAINER python -c "import urllib.request,sys; r=urllib.request.urlopen('http://127.0.0.1:5000/health',timeout=2); sys.exit(0 if r.status==200 else 1)"; then
                      echo "Application is UP"
                      docker exec $CONTAINER python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/api/status').read().decode())"
                      exit 0
                    fi
                    echo "waiting for app... ($i)"; sleep 2
                  done
                  docker logs $CONTAINER
                  exit 1
                '''
            }
        }
    }

    post {
        success { echo "Deployed build #${BUILD_NUMBER}: http://<jenkins-host>:${APP_PORT}" }
        failure { echo 'Pipeline failed - previous container (if any) was replaced; check logs above.' }
        always  { sh 'docker image prune -f || true' }
    }
}
