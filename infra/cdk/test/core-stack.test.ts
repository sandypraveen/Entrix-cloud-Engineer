import * as cdk from 'aws-cdk-lib';
import { Template, Match } from 'aws-cdk-lib/assertions';
import { EntrixCoreStack } from '../lib/entrix-core-stack';

test('Core stack includes API, DynamoDB with TTL, S3, Step Functions', () => {
  const app = new cdk.App();
  const stack = new EntrixCoreStack(app, 'TestCore', {
    env: { account: '111111111111', region: 'eu-west-1' },
  });
  const template = Template.fromStack(stack);

  // DynamoDB Table has TTL enabled
  template.hasResourceProperties('AWS::DynamoDB::Table', Match.objectLike({
    TimeToLiveSpecification: Match.objectLike({ Enabled: true }),
  }));

  // At least one S3 bucket
  expect(Object.keys(template.findResources('AWS::S3::Bucket')).length).toBeGreaterThan(0);

  // At least one Step Functions State Machine
  expect(Object.keys(template.findResources('AWS::StepFunctions::StateMachine')).length).toBeGreaterThan(0);

  // At least one API Gateway HTTP API
  expect(Object.keys(template.findResources('AWS::ApiGatewayV2::Api')).length).toBeGreaterThan(0);

  // At least one Lambda function
  expect(Object.keys(template.findResources('AWS::Lambda::Function')).length).toBeGreaterThan(0);
});
