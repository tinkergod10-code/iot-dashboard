pipeline {
    agent any

    // MQTT broker can be changed in "Build with Parameters"
    // (e.g. test.mosquitto.org at home, 192.168.232.253 in the lab).
    parameters {
        string(name: 'MQTT_HOST', defaultValue: '192.168.232.253', description: 'MQTT broker address')
    }

    // Automatically detect new commits on GitHub: check the repository every 2 minutes.
    // (If Jenkins is reachable from the internet, a GitHub webhook can be added as well.)
    triggers {
        pollSCM('H/2 * * * *')
    }

    environment {
        IMAGE     = 'iot-dashboard'
        CONTAINER = 'iot-dashboard'
        APP_PORT  = '5000'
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
                  python3 -m venv .venv
                  . .venv/bin/activate
                  pip install -q -r requirements-dev.txt
                  python -m compileall -q app tests tools run.py
                  echo "Syntax OK"
                '''
            }
        }

        stage('3. Unit tests') {
            steps {
                // No Arduino and no broker needed: tests use fake MQTT client.
                sh '. .venv/bin/activate && python -m pytest -v --junitxml=test-results.xml'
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
                    if docker exec $CONTAINER python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2)"; then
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
        success { echo "Deployed build #${BUILD_NUMBER} -> http://localhost:${APP_PORT}" }
        failure { echo 'Pipeline failed - see the log of the red stage.' }
    }
}
